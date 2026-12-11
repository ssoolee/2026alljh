"""원문 PDF를 낱장 이미지로: public/pages/<id>/<n>.webp (화면용) + t<n>.webp (썸네일).
(쪽별 PDF는 용량 때문에 만들지 않고, 화면에서 전체 PDF의 #page=N 으로 연다.)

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
        img, th = out / f"{i}.webp", out / f"t{i}.webp"
        if not force and img.exists() and th.exists():
            size += img.stat().st_size + th.stat().st_size
            continue
        zoom = WIDTH / page.rect.width
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        im = Image.open(io.BytesIO(pix.tobytes("png")))
        im.save(img, "WEBP", quality=QUALITY, method=4)
        im.thumbnail((THUMB, THUMB * 2))
        im.save(th, "WEBP", quality=60, method=4)
        made += 1
        size += img.stat().st_size + th.stat().st_size
    return doc_id, made, size


def main():
    force = "--force" in sys.argv
    ids = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not ids:
        cat = json.loads((ROOT / "data" / "catalog.json").read_text(encoding="utf-8"))
        ids = [d["id"] for d in cat["docs"] if any(f["ext"] == "pdf" for f in d["files"])]
    with ProcessPoolExecutor(max_workers=4) as ex:  # 다 쓰면 PC가 멈춤
        for doc_id, made, size in ex.map(work, [(i, force) for i in ids]):
            print(f"{doc_id} 새로 {made}쪽, 합계 {size / 1e6:.1f}MB", flush=True)


if __name__ == "__main__":
    main()
