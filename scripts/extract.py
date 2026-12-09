"""catalog.json의 문서마다 본문 텍스트를 뽑아 data/text/<id>.json에 쓴다.
PDF는 쪽 단위, HWPX/HWP는 일정 길이 구간 단위로 나눈다."""
import json, re, subprocess, sys, zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "text"
CHUNK = 2500  # HWP/HWPX 구간 길이(글자)


def tidy(t: str) -> str:
    t = t.replace(" ", " ").replace("\x0c", "")
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r" *\n *", "\n", t)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def chunks(text: str):
    paras, out, buf = text.split("\n"), [], ""
    for p in paras:
        if len(buf) + len(p) > CHUNK and buf:
            out.append(buf.strip()); buf = ""
        buf += p + "\n"
    if buf.strip():
        out.append(buf.strip())
    return out or [""]


def from_pdf(path):
    import pymupdf
    with pymupdf.open(path) as d:
        return [tidy(pg.get_text("text", sort=True)) for pg in d]


def from_hwpx(path):
    paras = []
    with zipfile.ZipFile(path) as z:
        secs = sorted((n for n in z.namelist() if re.match(r"Contents/section\d+\.xml$", n)),
                      key=lambda n: int(re.findall(r"\d+", n)[-1]))
        for n in secs:
            root = ET.fromstring(z.read(n))
            for p in root.iter():
                if p.tag.endswith("}p"):
                    s = "".join(t.text or "" for t in p.iter() if t.tag.endswith("}t"))
                    if s.strip():
                        paras.append(s)
    return chunks(tidy("\n".join(paras)))


def from_hwp(path):
    exe = Path(sys.executable).parent / "Scripts" / "hwp5txt.exe"
    r = subprocess.run([str(exe), str(path)], capture_output=True, timeout=900)
    return chunks(tidy(r.stdout.decode("utf-8", "replace")))


def work(doc):
    f = doc["files"][0]
    fn = {"pdf": from_pdf, "hwpx": from_hwpx, "hwp": from_hwp}[f["ext"]]
    try:
        pages = fn(f["src"])
        err = None
    except Exception as e:  # noqa
        pages, err = [""], repr(e)
    res = {"id": doc["id"], "source": f["ext"], "unit": "쪽" if f["ext"] == "pdf" else "구간",
           "pages": pages, "error": err}
    (OUT / f"{doc['id']}.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    empty = sum(1 for p in pages if len(p) < 30)
    return doc["id"], f["ext"], len(pages), empty, sum(map(len, pages)), err


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    cat = json.loads((ROOT / "data" / "catalog.json").read_text(encoding="utf-8"))
    todo = [d for d in cat["docs"] if len(sys.argv) < 2 or d["id"] in sys.argv[1:]]
    with ProcessPoolExecutor(6) as ex:
        for r in ex.map(work, todo):
            print(*r, flush=True)
