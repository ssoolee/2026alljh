"""PDF 글꼴 정보로 문서 구조(제목 계층·문단·목록·표)를 뽑아 data/struct/<id>.json 으로 저장한다.

- 본문 글자 크기(가장 많이 쓰인 크기)보다 큰 글자 단계를 제목 1~3단계로 본다.
- 머리말·꼬리말(쪽마다 되풀이되는 줄)은 뺀다.
- 표는 PyMuPDF find_tables로 찾아 행·열로 넣고, 표 안의 줄은 문단에서 뺀다.
- 목차: PDF 책갈피가 있으면 책갈피, 없으면 찾은 제목으로 만든다.

사용: python scripts/structure.py d032 d035   (인자 없으면 PDF가 있는 문서 전부)
"""
import collections, gzip, json, re, sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "struct"
CACHE = OUT / "raw"

BULLET = re.compile(r"^\s*([○●◦•∙·□■▪▫◆◇▶▷►☞※\*\-–—]|[①-⑳]|[ⓐ-ⓩ]|[가-하]\.|\(?[0-9]{1,2}[.)]|\([가-하]\)|[ⅰ-ⅹⅠ-Ⅹ]\.?)\s*")
SURR = re.compile(r"[\ud800-\udfff]")
NOISE = re.compile(r"[\s\d\-–·|╷ⅰ-ⅹivxlcIVXLC]+")


def rnd(x):
    return round(x * 2) / 2


def page_lines(page):
    """쪽의 글줄 목록: (y0, x0, x1, size, bold, text, block_no)"""
    out = []
    d = page.get_text("dict")
    for bi, b in enumerate(d["blocks"]):
        if b["type"] != 0:
            continue
        for l in b["lines"]:
            spans = [s for s in l["spans"] if s["text"].strip()]
            if not spans:
                continue
            text = SURR.sub("", "".join(s["text"] for s in l["spans"])).strip()  # 깨진 글자(짝 없는 서로게이트) 빼기
            # 줄의 대표 크기 = 글자 수가 가장 많은 span의 크기
            main = max(spans, key=lambda s: len(s["text"].strip()))
            bold = bool(main["flags"] & 16) or bool(re.search(r"Bold|Black|Heavy|ExtraBold|SemiBold|-[6-9]", main["font"]))
            x0, y0, x1, y1 = l["bbox"]
            out.append([y0, x0, x1, rnd(main["size"]), bold, text, bi, y1])
    return out


def find_tables(page):
    res = []
    try:
        for t in page.find_tables().tables:
            rows = [[(c or "").replace("\n", " ").strip() for c in r] for r in t.extract()]
            rows = [r for r in rows if any(r)]
            if len(rows) >= 2 and max(len(r) for r in rows) >= 2:
                res.append((t.bbox, rows))
    except Exception:
        pass
    return res


def inside(bbox, y, x):
    x0, y0, x1, y1 = bbox
    return x0 - 2 <= x <= x1 + 2 and y0 - 2 <= y <= y1 + 2


def analyse(doc_id):
    cat = json.loads((ROOT / "data" / "catalog.json").read_text(encoding="utf-8"))
    d = next(x for x in cat["docs"] if x["id"] == doc_id)
    pdf = next((f for f in d["files"] if f["ext"] == "pdf"), None)
    if not pdf:
        return doc_id, "pdf 없음"
    doc = pymupdf.open(ROOT / "public" / "files" / pdf["key"])
    H = doc[0].rect.height if len(doc) else 800

    pages = []
    sizes = collections.Counter()
    stat = collections.defaultdict(lambda: {"n": 0, "chars": 0, "pages": set()})
    edge = collections.Counter()
    cache = CACHE / f"{doc_id}.json.gz"
    if cache.exists() and cache.stat().st_mtime > (ROOT / "public" / "files" / pdf["key"]).stat().st_mtime:
        raw = json.loads(gzip.decompress(cache.read_bytes()))
    else:
        raw = [(pno, page.rect.height, page_lines(page), find_tables(page)) for pno, page in enumerate(doc, 1)]
        CACHE.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(gzip.compress(SURR.sub("", json.dumps(raw, ensure_ascii=False)).encode()))
    # OCR로 다시 읽은 쪽(글꼴이 깨진 쪽 등)은 PDF 글자 조각 대신 OCR 줄을 문단으로 쓴다
    tpath = ROOT / "data" / "text" / f"{doc_id}.json"
    txt = json.loads(tpath.read_text(encoding="utf-8")) if tpath.exists() else {}
    ocr = set(txt.get("ocr_pages", []))
    for pno, ph, lines, tables in raw:
        if pno in ocr:
            pages.append((pno, ph, None, []))
            continue
        pages.append((pno, ph, lines, tables))
        for y0, x0, x1, size, bold, text, bi, y1 in lines:
            sizes[size] += len(text)
            st = stat[size]
            st["n"] += 1; st["chars"] += len(text); st["pages"].add(pno)
            if y0 < ph * 0.08 or y0 > ph * 0.92:
                edge[NOISE.sub("", text)] += 1
    if not sizes:
        return doc_id, "글자 없음"
    body = sizes.most_common(1)[0][0]
    nlines = sum(st["n"] for st in stat.values())
    # 제목 후보 크기: 본문보다 1.5pt 이상 크고, 여러 쪽(4쪽 이상)에 나오며, 줄이 짧은(평균 40자 이하) 크기.
    # 표지·간지처럼 몇 번만 나오는 아주 큰 글자와, 본문보다 큰 실제 본문 크기(줄이 김)는 빠진다.
    cand = [s for s, st in stat.items()
            if s >= body + 1.5 and len(st["pages"]) >= 4 and st["chars"] / st["n"] <= 40 and s <= body * 3
            and st["n"] <= nlines * 0.08]
    big = sorted(cand, reverse=True)[:5]
    tiers = {s: i + 1 for i, s in enumerate(big)}
    repeated = {k for k, n in edge.items() if n >= max(3, len(doc) * 0.15) and k}

    blocks = []
    for k, (pno, ph, lines, tables) in enumerate(pages):
        if lines is None:  # OCR 쪽: 줄마다 본문 크기 문단으로
            ol = [t.strip() for t in (txt["pages"][pno - 1] or "").split("\n") if t.strip()]
            lines = [(ph * (0.1 + 0.8 * i / max(1, len(ol))), 0, 1, body, False, t, 0,
                      ph * (0.1 + 0.8 * i / max(1, len(ol))) + 1) for i, t in enumerate(ol)]
            pages[k] = (pno, ph, lines, tables)
        items = []  # (y, kind, payload)
        for bbox, rows in tables:
            items.append((bbox[1], "table", rows))
        prev = None
        for y0, x0, x1, size, bold, text, bi, y1 in lines:
            if (y0 < ph * 0.08 or y0 > ph * 0.92) and (NOISE.sub("", text) in repeated or "╷" in text or NOISE.fullmatch(text)):
                continue
            if any(inside(b, (y0 + y1) / 2, (x0 + x1) / 2) for b, _ in tables):
                continue
            lvl = tiers.get(size)
            if lvl and len(text) <= 60:
                kind = f"h{lvl}"
            elif bold and len(text) <= 30 and size >= body + 1 and not text.endswith((".", "다")):
                kind = "h5"  # 굵고 짧은 줄 = 가장 작은 소제목
            elif BULLET.match(text):
                kind = "li"
            elif size < body - 1:
                kind = "small"
            else:
                kind = "p"
            # 앞 줄과 이어지는 줄인지: 같은 블록, 비슷한 크기, 줄 간격 작음, 목록 기호로 시작 안 함
            if (prev and kind in ("p", "small") and prev["k"] in ("p", "li", "small")
                    and (prev["b"] == bi or prev["x"] - 15 <= x0 <= prev["x"] + 40)
                    and abs(prev["s"] - size) < 1 and -2 < y0 - prev["y1"] < size * 0.9):
                prev["text"] += ("" if prev["text"].endswith(("-", "/")) else " ") + text
                prev["y1"] = y1
                continue
            if (prev and prev["k"].startswith("h") and len(prev["text"].strip()) <= 3 and len(text) <= 60
                    and abs(y0 - prev["y"]) < max(size, prev["s"]) * 1.2):
                prev["text"] += " " + text  # 따로 찍힌 제목 번호("2", "가", "01") + 제목 글
                prev["y1"] = y1
                continue
            if (prev and kind == prev["k"] and kind.startswith("h") and prev["b"] == bi and y0 - prev["y1"] < size * 0.6):
                prev["text"] += " " + text  # 두 줄로 나뉜 제목
                prev["y1"] = y1
                continue
            prev = {"k": kind, "text": text, "b": bi, "s": size, "y1": y1, "y": y0, "x": x0}
            items.append((y0, "line", prev))
        # 표와 글줄을 쪽 안의 세로 위치 순서로 (글줄끼리는 원래 순서 유지)
        order = []
        for y, kind, payload in items:
            order.append((y, kind, payload))
        line_seq = [o for o in order if o[1] == "line"]
        tab_seq = sorted([o for o in order if o[1] == "table"], key=lambda o: o[0])
        merged, ti = [], 0
        for o in line_seq:
            while ti < len(tab_seq) and tab_seq[ti][0] <= o[0]:
                merged.append(tab_seq[ti]); ti += 1
            merged.append(o)
        merged += tab_seq[ti:]
        for y, kind, payload in merged:
            if kind == "table":
                blocks.append({"p": pno, "k": "table", "rows": payload})
            else:
                t = re.sub(r"\s+", " ", payload["text"]).strip()
                if t:
                    blocks.append({"p": pno, "k": payload["k"], "t": t})

    # 목차
    toc = []
    bm = [e for e in doc.get_toc() if e[2] >= 1]
    if len(bm) >= 3:
        lv0 = min(e[0] for e in bm if e[1].strip() not in ("책갈피",))
        for lv, title, page in bm:
            title = re.sub(r"\s+", " ", title).strip()
            if title in ("책갈피",) or lv - lv0 > 2 or lv < lv0:
                continue
            toc.append({"lv": lv - lv0 + 1, "t": title, "p": page})
        # 맨 위 단계가 문서 제목 하나뿐이면 한 단계 내림
        if sum(1 for e in toc if e["lv"] == 1) == 1 and len(toc) > 3:
            toc = [{"lv": e["lv"] - 1, "t": e["t"], "p": e["p"]} for e in toc if e["lv"] > 1]
        source = "bookmark"
    else:
        for i, b in enumerate(blocks):
            if b["k"] in ("h1", "h2") and len(b["t"]) >= 2 and not NOISE.fullmatch(b["t"]):
                toc.append({"lv": int(b["k"][1]), "t": b["t"], "p": b["p"]})
        source = "headings"
    # 제목 블록에 앵커 번호
    n = 0
    for b in blocks:
        if b["k"].startswith("h"):
            n += 1
            b["id"] = f"s{n}"
    res = {"id": doc_id, "pages": len(doc), "body": body, "tiers": {str(k): v for k, v in tiers.items()},
           "toc_source": source, "toc": toc, "blocks": blocks}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{doc_id}.json").write_text(SURR.sub("", json.dumps(res, ensure_ascii=False)), encoding="utf-8")
    kinds = collections.Counter(b["k"] for b in blocks)
    return doc_id, f"body={body} tiers={tiers} toc={len(toc)}({source}) {dict(kinds)}"


def main():
    ids = sys.argv[1:]
    if not ids:
        cat = json.loads((ROOT / "data" / "catalog.json").read_text(encoding="utf-8"))
        ids = [d["id"] for d in cat["docs"] if any(f["ext"] == "pdf" for f in d["files"])]
    with ProcessPoolExecutor(max_workers=4) as ex:  # 다 쓰면 PC가 멈춤
        futs = {ex.submit(analyse, i): i for i in ids}
        for fut in as_completed(futs):
            try:
                doc_id, msg = fut.result()
                print(doc_id, msg, flush=True)
            except Exception as err:  # 한 문서가 실패해도 나머지는 계속
                print(futs[fut], "실패:", repr(err), flush=True)


if __name__ == "__main__":
    main()
