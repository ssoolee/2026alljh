"""원문 PDF를 낱장으로: public/pages/<id>/<n>.webp (화면용 이미지) + <n>.pdf (쪽별 PDF).

사용: python scripts/pages.py d032 d035   (인자 없으면 PDF가 있는 문서 전부)
이미 만든 쪽은 건너뛴다(--force로 다시 만들기).
"""
import io, json, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pymupdf
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "public" / "pages"
WIDTH = 1100      # 이미지 가로 픽셀
THUMB = 180       # 썸네일 가로 픽셀
QUALITY = 72


def work(args):
    doc_id, force = args
    cat = json.loads((ROOT / "data" / "catalog.json").read_text(encoding="utf-8"))
    d = next(x for x in cat["docs"] if x["id"] == doc_id)
    pdf = next((f for f in d["files"] if f["ext"] == "pdf"), None)
    if not pdf:
        return doc_id, 0, 0
    src = pymupdf.open(ROOT / "public" / "files" / pdf["key"])
    out = OUT / doc_id
    out.mkdir(parents=True, exist_ok=True)
    made, size = 0, 0
    for i, page in enumerate(src, 1):
        img, th, one = out / f"{i}.webp", out / f"t{i}.webp", out / f"{i}.pdf"
        if not force and img.exists() and th.exists() and one.exists():
            size += img.stat().st_size + th.stat().st_size + one.stat().st_size
            continue
        zoom = WIDTH / page.rect.width
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        im = Image.open(io.BytesIO(pix.tobytes("png")))
        im.save(img, "WEBP", quality=QUALITY, method=4)
        im.thumbnail((THUMB, THUMB * 2))
        im.save(th, "WEBP", quality=60, method=4)
        p1 = pymupdf.open()
        p1.insert_pdf(src, from_page=i - 1, to_page=i - 1)
        try:
            p1.subset_fonts()  # 그 쪽에 쓰인 글자만 남겨 용량을 1/4로
        except Exception:
            pass
        p1.save(one, garbage=4, deflate=True, deflate_fonts=True)
        p1.close()
        made += 1
        size += img.stat().st_size + th.stat().st_size + one.stat().st_size
    return doc_id, made, size


def main():
    force = "--force" in sys.argv
    ids = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not ids:
        cat = json.loads((ROOT / "data" / "catalog.json").read_text(encoding="utf-8"))
        ids = [d["id"] for d in cat["docs"] if any(f["ext"] == "pdf" for f in d["files"])]
    with ProcessPoolExecutor() as ex:
        for doc_id, made, size in ex.map(work, [(i, force) for i in ids]):
            print(f"{doc_id} 새로 {made}쪽, 합계 {size / 1e6:.1f}MB", flush=True)


if __name__ == "__main__":
    main()
