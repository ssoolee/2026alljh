"""스캔 PDF(텍스트 없는 쪽)를 Windows 내장 한국어 OCR로 읽어 data/text/<id>.json에 채운다.

사용: python scripts/ocr.py d074 [--pages 1-3] [--dry]
필요: pymupdf, winrt-Windows.Media.Ocr 등 (README 참고), Windows 한국어 OCR 언어팩
"""
import argparse, asyncio, json
from pathlib import Path

import pymupdf
from winrt.windows.globalization import Language
from winrt.windows.graphics.imaging import BitmapDecoder
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream

ROOT = Path(__file__).resolve().parent.parent
DPI = 300


async def ocr_png(engine, png: bytes) -> str:
    stream = InMemoryRandomAccessStream()
    w = DataWriter(stream)
    w.write_bytes(png)
    await w.store_async()
    stream.seek(0)
    bmp = await (await BitmapDecoder.create_async(stream)).get_software_bitmap_async()
    res = await engine.recognize_async(bmp)
    # Windows OCR은 한글 낱자 사이에 공백을 넣는 경우가 있어 줄 단위로만 모은다
    return "\n".join(line.text for line in res.lines)


def render(page, max_dim):
    zoom = DPI / 72
    scale = min(zoom, max_dim / max(page.rect.width, page.rect.height))
    return page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csGRAY).tobytes("png")


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("doc")
    ap.add_argument("--pages", help="예: 1-3 (기본: 텍스트 없는 쪽 전부)")
    ap.add_argument("--dry", action="store_true", help="저장하지 않고 출력만")
    a = ap.parse_args()

    cat = json.loads((ROOT / "data" / "catalog.json").read_text(encoding="utf-8"))
    d = next(x for x in cat["docs"] if x["id"] == a.doc)
    pdf = next(f for f in d["files"] if f["ext"] == "pdf")
    tpath = ROOT / "data" / "text" / f"{a.doc}.json"
    txt = json.loads(tpath.read_text(encoding="utf-8"))

    engine = OcrEngine.try_create_from_language(Language("ko"))
    if engine is None:
        raise SystemExit("Windows 한국어 OCR 언어팩이 없습니다.")
    doc = pymupdf.open(ROOT / "public" / "files" / pdf["key"])
    if a.pages:
        s, _, e = a.pages.partition("-")
        targets = range(int(s), int(e or s) + 1)
    else:
        targets = [i + 1 for i, t in enumerate(txt["pages"]) if not (t or "").strip()]

    ocr_pages = set(txt.get("ocr_pages", []))
    for n in targets:
        text = (await ocr_png(engine, render(doc[n - 1], OcrEngine.max_image_dimension))).strip()
        if a.dry:
            print(f"=== {n}쪽 ({len(text)}자)\n{text[:1500]}\n")
            continue
        txt["pages"][n - 1] = text
        if text:
            ocr_pages.add(n)
        print(f"{n}/{len(doc)}쪽 {len(text)}자", flush=True)
    if not a.dry:
        txt["ocr_pages"] = sorted(ocr_pages)
        tpath.write_text(json.dumps(txt, ensure_ascii=False), encoding="utf-8")
        print("저장:", tpath)


if __name__ == "__main__":
    asyncio.run(main())
