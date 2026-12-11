"""data/hero/<id>.json 요약을 원문과 대조한다.

사용: python scripts/hero_check.py [d037 d022 ...]   (생략하면 전체)
검사: 모든 항목의 q가 p쪽 텍스트에 있는지(공백 무시), 전화번호가 원문에 있는지,
      유의사항 10개, 업무 흐름 4~8단계, 필수 칸 존재.
"""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HERO = ROOT / "data" / "hero"
KEYS = ["criteria", "support", "flow", "roles", "cautions", "contacts"]
WS = re.compile(r"\s+")


def squash(s):
    return WS.sub("", s or "").replace("･", "·").replace("ㆍ", "·")


def digits(s):
    return re.sub(r"\D", "", s or "")


def check(d_id):
    errs = []
    h = json.loads((HERO / f"{d_id}.json").read_text(encoding="utf-8"))
    pages = json.loads((ROOT / "data" / "text" / f"{d_id}.json").read_text(encoding="utf-8"))["pages"]
    sq = [squash(p) for p in pages]
    alld = digits("".join(pages))
    if h.get("id") != d_id:
        errs.append("id 불일치")
    if not (h.get("summary") or "").strip():
        errs.append("summary 없음")
    for k in KEYS:
        if not isinstance(h.get(k), list):
            errs.append(f"{k} 없음")
            continue
        for i, it in enumerate(h[k], 1):
            p, q = it.get("p"), it.get("q")
            if not isinstance(p, int) or not 1 <= p <= len(pages):
                errs.append(f"{k}[{i}] 쪽 번호 잘못됨: {p}")
                continue
            if not q or len(squash(q)) < 6:
                errs.append(f"{k}[{i}] 인용(q) 없음/짧음")
            elif squash(q) not in sq[p - 1]:
                near = [n + 1 for n in range(max(0, p - 3), min(len(pages), p + 2)) if squash(q) in sq[n]]
                errs.append(f"{k}[{i}] p{p}에 인용 없음" + (f" (p{near[0]}에 있음)" if near else "") + f": {q[:30]}")
            if k == "contacts" and it.get("tel"):
                for t in re.split(r"[,/]", it["tel"]):
                    if digits(t) and digits(t) not in alld:
                        errs.append(f"contacts[{i}] 전화번호가 원문에 없음: {t.strip()}")
    if isinstance(h.get("cautions"), list) and len(h["cautions"]) != 10:
        errs.append(f"유의사항 {len(h['cautions'])}개 (10개여야 함)")
    if isinstance(h.get("flow"), list) and not 4 <= len(h["flow"]) <= 8:
        errs.append(f"업무 흐름 {len(h['flow'])}단계 (4~8)")
    return errs


def main():
    ids = sys.argv[1:] or sorted(p.stem for p in HERO.glob("d*.json"))
    bad = 0
    for d_id in ids:
        if not (HERO / f"{d_id}.json").exists():
            print(d_id, "파일 없음"); bad += 1; continue
        try:
            errs = check(d_id)
        except Exception as ex:  # JSON 오류 등
            errs = [f"읽기 실패: {ex}"]
        if errs:
            bad += 1
            print(d_id, f"오류 {len(errs)}건")
            for x in errs:
                print("  -", x)
        else:
            print(d_id, "OK")
    print(f"{len(ids)}개 중 {len(ids) - bad}개 통과")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
