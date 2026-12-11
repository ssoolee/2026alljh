"""원본 다운로드 폴더를 읽어 문서 목록(data/catalog.json)을 만든다. 원본은 읽기만 한다."""
import hashlib, json, re, sys
from pathlib import Path

SRC = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\ai\ksswa\downloads")
OUT = Path(__file__).resolve().parent.parent / "data" / "catalog.json"

DOC_EXT = {".pdf", ".hwp", ".hwpx"}
REL_EXT = {".xlsx", ".xlsm"}
SKIP_EXT = {".jpg", ".jpeg", ".png"}
# 사이트에서 뺀 자료(폴더 번호). id를 매긴 뒤에 빼서 다른 문서 주소가 바뀌지 않게 한다.
EXCLUDE_FOLDERS = {"370905"}  # d070 보도자료(2027년 보건복지부 예산안 발표)
TEXT_PRIORITY = {".pdf": 0, ".hwpx": 1, ".hwp": 2}

# 이름이 달라도 같은 문서로 묶을 파일: (폴더, 파일명) -> (폴더, 대상 파일명)
MERGE = {
    ("354356", "2026년 농식품 바우처 사업시행지침.hwpx"): ("354356", "2026년 농식품바우처 지침.pdf"),
    ("355484", "2026년도국민기초생활보장사업안내(정오표반영).hwp"): ("355095", "★2026년+국민기초생활보장+사업안내(홈페이지).pdf"),
}

# 정오표·zip을 붙일 폴더를 다른 폴더로 돌릴 때
FOLDER_ALIAS = {"355504": "355236"}
# 파일명이 내용을 알려주지 않는 문서의 제목
TITLE = {"2026.01No.351.03.pdf": "2026년 보건복지분야 정책 전망 (보건복지 이슈앤포커스 제351호)"}

CATEGORIES = [
    ("노인·통합돌봄", ["통합돌봄", "기초연금", "노인", "장사업무"]),
    ("장애인", ["장애"]),
    ("기초생활보장", ["기초생활", "기초생계", "국민기초", "주거급여", "교육급여", "교육비"]),
    ("차상위·긴급복지", ["차상위", "긴급", "희망풍차", "노숙인"]),
    ("의료급여·건강", ["의료급여", "근로능력", "재택의료", "자살예방"]),
    ("아동·보육·가족", ["아동", "보육", "아이돌봄", "부모급여", "한부모", "결식"]),
    ("자활·자산형성", ["자활", "저축계좌", "자산형성"]),
    ("시설·법인", ["시설", "법인", "인건비", "자원봉사"]),
    ("전달체계·공통업무", ["공통업무", "찾아가는", "희망복지", "협의체", "사회보장제도", "민원",
                      "안전매트", "투자사업", "나에게", "연찬회", "선정기준"]),
]
CAT_ORDER = [c for c, _ in CATEGORIES] + ["정책·예산·기타", "계산기·엑셀자료"]


def clean_title(stem: str) -> str:
    t = stem.replace("+", " ").replace("★", "").replace("_", " ")
    t = re.sub(r"[「」｢｣]", "", t)
    t = re.sub(r"\s*\(\d\)$", "", t)
    return re.sub(r"\s+", " ", t).strip()


def norm(stem: str) -> str:
    return re.sub(r"[\s+★_]", "", stem)


def category(title: str) -> str:
    for cat, kws in CATEGORIES:
        if any(k in title for k in kws):
            return cat
    return "정책·예산·기타"


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    files = sorted(p for p in SRC.rglob("*") if p.is_file())
    seen_hash = {}
    docs = {}       # key -> doc
    pending = []    # 정오표·zip 등 나중에 붙일 것
    related = []
    dups = []
    for p in files:
        folder, ext = p.parent.name, p.suffix.lower()
        if ext in SKIP_EXT:
            continue
        h = sha(p)
        if h in seen_hash:
            dups.append([str(p), seen_hash[h]])
            FOLDER_ALIAS.setdefault(folder, Path(seen_hash[h]).parent.name)
            continue
        seen_hash[h] = str(p)
        rec = {"src": str(p), "name": p.name, "ext": ext[1:], "size": p.stat().st_size}
        if ext in REL_EXT:
            related.append({**rec, "folder": folder, "title": clean_title(p.stem)})
            continue
        if ext == ".zip" or "정오표" in p.name and "반영" not in p.name:
            pending.append((folder, p, rec))
            continue
        if ext not in DOC_EXT:
            continue
        target = MERGE.get((folder, p.name))
        key = (target[0], norm(Path(target[1]).stem)) if target else (folder, norm(p.stem))
        d = docs.setdefault(key, {"folder": key[0], "files": [], "errata": []})
        d["files"].append(rec)

    by_folder = {}
    for k, d in docs.items():
        by_folder.setdefault(d["folder"], []).append(d)
    for folder, p, rec in pending:
        cands = by_folder.get(folder) or by_folder.get(FOLDER_ALIAS.get(folder))
        if not cands:
            print("붙일 곳 없음:", p, file=sys.stderr)
            continue
        main_doc = max(cands, key=lambda d: max(f["size"] for f in d["files"]))
        (main_doc["errata"] if "정오표" in p.name else main_doc["files"]).append(rec)

    out = []
    for d in docs.values():
        d["files"].sort(key=lambda f: (TEXT_PRIORITY.get("." + f["ext"], 9), -f["size"]))
        primary = d["files"][0]
        title = TITLE.get(primary["name"]) or clean_title(Path(primary["name"]).stem)
        d["title"] = title
        d["category"] = category(title)
        d["year"] = 2025 if "2025" in title and "2026" not in title else 2026
        out.append(d)
    out.sort(key=lambda d: (CAT_ORDER.index(d["category"]), d["year"] != 2026, d["title"]))
    for i, d in enumerate(out, 1):
        d["id"] = f"d{i:03d}"
        for j, f in enumerate(d["files"] + d["errata"]):
            f["key"] = f"{d['id']}-{j}.{f['ext']}"
    out = [d for d in out if d["folder"] not in EXCLUDE_FOLDERS]
    for i, r in enumerate(related, 1):
        r["key"] = f"x{i:03d}.{r['ext']}"
        r["category"] = "계산기·엑셀자료"

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"categories": CAT_ORDER, "docs": out, "related": related,
                               "duplicates": dups}, ensure_ascii=False, indent=1), encoding="utf-8")
    for d in out:
        print(d["id"], d["category"], d["title"], [f["ext"] for f in d["files"]], len(d["errata"]))
    print(f"문서 {len(out)}개, 관련자료 {len(related)}개, 중복 {len(dups)}개")


if __name__ == "__main__":
    main()
