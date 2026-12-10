"""catalog.json + data/text/*.json → public/ 정적 사이트."""
import html, json, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUB = ROOT / "public"
PER = 50  # 한 HTML에 담는 쪽 수
SITE = "2026 복지 사업안내·지침 모음"
e = html.escape


def size(n):
    return f"{n/1048576:.1f}MB" if n >= 1048576 else f"{max(1, n//1024)}KB"


def head(title, desc=""):
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc or SITE)}">
<link rel="preload" href="/assets/fonts/Freesentation-4Regular.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/assets/style.css">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>📘</text></svg>">
</head>"""


TOPBAR = f"""<header class="top"><div class="wrap">
<a class="brand" href="/"><b>2026</b> 복지 사업안내·지침</a><span class="sp"></span>
<button class="fsbtn" data-fs="-1" title="글자 작게" aria-label="글자 작게">가-</button>
<button class="fsbtn" data-fs="1" title="글자 크게" aria-label="글자 크게">가+</button>
</div></header>"""

FOOT = """<footer class="wrap">각 부처·기관이 배포한 사업안내·지침을 모아 본문 텍스트와 원문을 함께 제공합니다.<br>
텍스트는 원문에서 자동으로 뽑은 것이라 표·그림이 어긋날 수 있으니, 업무 판단은 반드시 원문으로 확인하세요.</footer>
<button class="totop" aria-label="맨 위로">↑</button><div class="toast" role="status"></div>
<script src="/assets/app.js" defer></script></body></html>"""


def badges(d, pages=None):
    b = [f'<span class="badge cat">{e(d["category"])}</span>']
    if d["year"] == 2025:
        b.append('<span class="badge old">2025년 자료</span>')
    if d["errata"]:
        b.append('<span class="badge warn">정오표 있음</span>')
    fm = "·".join(dict.fromkeys(f["ext"].upper() for f in d["files"]))
    b.append(f'<span class="badge">{fm}</span>')
    if pages:
        b.append(f'<span class="badge">{pages}</span>')
    return " ".join(b)


def pdf_of(d):
    return next((f for f in d["files"] if f["ext"] == "pdf"), None)


def dl_buttons(d):
    out = []
    for f in d["files"]:
        out.append(f'<a class="btn" href="/files/{f["key"]}" download="{e(f["name"])}">⬇ {f["ext"].upper()} 내려받기 <small>({size(f["size"])})</small></a>')
    for f in d["errata"]:
        out.append(f'<a class="btn" style="border-color:var(--warn);color:var(--warn)" href="/files/{f["key"]}" download="{e(f["name"])}">⬇ 정오표 ({f["ext"].upper()})</a>')
    return "".join(out)


def doc_pages(d, txt):
    pages = txt["pages"]
    unit = txt["unit"]
    is_pdf_text = txt["source"] == "pdf"
    pdf = pdf_of(d)
    total = len(pages)
    scanned = sum(len(p) for p in pages) == 0
    nparts = 1 if scanned else (total + PER - 1) // PER
    out_dir = PUB / "docs" / d["id"]
    out_dir.mkdir(parents=True, exist_ok=True)
    ocr = set(txt.get("ocr_pages", []))
    pages_label = f"{total}{unit}" if not scanned else "스캔본"
    if ocr:
        pages_label += " · OCR"

    def href(k):
        return f"/docs/{d['id']}/" + ("" if k == 1 else f"p{k}.html")

    for k in range(1, nparts + 1):
        s, t = (k - 1) * PER + 1, min(k * PER, total)
        rng = f"{s}–{t}{unit}"
        parts = ""
        if nparts > 1:
            parts = '<nav class="parts" aria-label="구간">' + "".join(
                f'<a href="{href(i)}" class="{"on" if i == k else ""}">{(i-1)*PER+1}–{min(i*PER, total)}</a>'
                for i in range(1, nparts + 1)) + "</nav>"
        tools = "" if scanned else f"""<div class="tools">
<form id="jumpform"><input id="jump" type="number" min="1" max="{total}" inputmode="numeric" placeholder="{unit} 번호" aria-label="{unit} 번호로 이동"> <button class="btn">이동</button></form>
<form id="findform" style="display:flex;gap:.5rem;flex:1"><input id="find" class="find" type="search" placeholder="이 문서 안에서 찾기 (예: 소득인정액)" aria-label="이 문서 안에서 찾기"><button class="btn pri">찾기</button></form>
<a class="btn" href="#orig">원문 보기 ↓</a></div>
<div id="findout"></div>"""

        if scanned:
            body = '<div class="notice">이 문서는 스캔 이미지로 되어 있어 텍스트를 뽑을 수 없습니다. 아래 <a href="#orig">원문</a>에서 내용을 확인하세요.</div>'
            toc = ""
        else:
            secs, links = [], []
            for n in range(s, t + 1):
                p = pages[n - 1]
                view = (f'<a data-pagefind-ignore href="/files/{pdf["key"]}#page={n}" target="_blank" rel="noopener">원문 {n}쪽 ↗</a>'
                        if is_pdf_text and pdf else "")
                text = (f"<pre>{e(p)}</pre>" if len(p) >= 30 else
                        (f"<pre>{e(p)}</pre>" if p else "") +
                        '<p class="none">이 쪽에는 글자가 거의 없습니다(표지·그림·표 이미지일 수 있음). 원문으로 확인하세요.</p>')
                if n in ocr:
                    view += '<span class="ocr" data-pagefind-ignore title="스캔 이미지를 글자 인식(OCR)으로 읽은 쪽">OCR</span>'
                secs.append(f'<section class="page"><h3 id="p-{n}"><span class="n">{n}{unit}</span>{view}'
                            f'<button data-pagefind-ignore type="button" data-copy="p-{n}">링크 복사</button></h3>{text}</section>')
                links.append(f'<a href="#p-{n}">{n}</a>')
            body = "".join(secs)
            if ocr:
                body = ('<div class="notice" data-pagefind-ignore>이 문서는 스캔 이미지라서 <b>글자 인식(OCR)</b>으로 텍스트를 만들었습니다. '
                        '글자가 틀리거나 빠진 곳이 많을 수 있으니 반드시 원문으로 확인하세요.</div>') + body
            toc = f'<nav class="toc" aria-label="{unit} 목차"><b>{rng}</b>{"".join(links)}</nav>'

        pager = ""
        if nparts > 1:
            prev = f'<a class="btn" href="{href(k-1)}">← 앞 {PER}{unit}</a>' if k > 1 else "<span></span>"
            nxt = f'<a class="btn pri" href="{href(k+1)}">다음 {PER}{unit} →</a>' if k < nparts else "<span></span>"
            pager = f'<div class="pager">{prev}{nxt}</div>'

        errata_note = ('<div class="notice">이 문서에는 <b>정오표</b>가 있습니다. 바뀐 내용은 아래 정오표 파일로 확인하세요.</div>'
                       if d["errata"] else "")
        frame = ""
        if pdf:
            frame = (f'<iframe loading="lazy" title="원문 PDF" src="/files/{pdf["key"]}#page={s if is_pdf_text else 1}"></iframe>'
                     f'<p style="font-size:.85rem;color:var(--sub);margin:.4rem 0 0">화면에 PDF가 보이지 않으면(휴대폰 등) '
                     f'<a href="/files/{pdf["key"]}" target="_blank" rel="noopener">새 창에서 원문 열기</a>를 누르세요.</p>')
        elif any(f["ext"] in ("hwp", "hwpx") for f in d["files"]):
            frame = '<p style="color:var(--sub)">한글(HWP/HWPX) 원문입니다. 내려받아 한글 프로그램이나 한컴 뷰어로 여세요.</p>'

        title = d["title"]
        doc_title = f"{title} ({rng})" if nparts > 1 else title
        page_html = f"""{head(doc_title + " | " + SITE, f"{title} 본문 텍스트와 원문")}
<body data-unit="{unit}">{TOPBAR}
<main class="wrap" id="doc" data-id="{d['id']}" data-per="{PER}" data-total="{total}">
<p class="crumb"><a href="/">처음</a> › <a href="/?cat={e(d['category'])}">{e(d['category'])}</a></p>
<div class="dochead"><div class="meta">{badges(d, pages_label)}</div>
<h1>{e(title)}</h1>
<div class="acts">{f'<a class="btn pri" href="/files/{pdf["key"]}" target="_blank" rel="noopener">원문 PDF 새 창 ↗</a>' if pdf else ''}<a class="btn" href="#orig">원문 내려받기</a></div>
{tools}{parts}</div>
<div class="layout">{toc}<div>
<div class="sechead"><span class="label">① 텍스트</span><h2>{"본문 텍스트" if scanned else "본문 텍스트 · " + rng}</h2></div>
<div data-pagefind-body data-pagefind-meta="title:{e(doc_title)}" data-pagefind-filter="doc:{d['id']}">
<span data-pagefind-filter="분야" hidden>{e(d['category'])}</span>{body}</div>
{pager}
<section class="orig" id="orig"><div class="sechead"><span class="label org">② 원문</span><h2>원문 보기 · 내려받기</h2></div>
{errata_note}<div class="dl">{dl_buttons(d)}</div>{frame}</section>
</div></div></main>{FOOT}"""
        (out_dir / ("index.html" if k == 1 else f"p{k}.html")).write_text(page_html, encoding="utf-8")
    return pages_label


def home(cat, labels):
    docs = cat["docs"]
    counts = {c: sum(1 for d in docs if d["category"] == c) for c in cat["categories"]}
    chips = [f'<button class="chip" data-cat="전체" aria-pressed="true">전체<small>{len(docs)}</small></button>']
    chips += [f'<button class="chip" data-cat="{e(c)}" aria-pressed="false">{e(c)}<small>{n}</small></button>'
              for c, n in counts.items() if n]
    secs = []
    for c in cat["categories"]:
        ds = [d for d in docs if d["category"] == c]
        if not ds:
            continue
        cards = []
        for d in ds:
            pdf = pdf_of(d)
            cards.append(f"""<article class="card" data-cat="{e(c)}" data-title="{e(d['title'])}">
<div class="meta">{badges(d, labels[d['id']])}</div>
<h3><a href="/docs/{d['id']}/">{e(d['title'])}</a></h3>
<div class="acts"><a class="btn pri" href="/docs/{d['id']}/">텍스트 보기</a>{f'<a class="btn" href="/files/{pdf["key"]}" target="_blank" rel="noopener">원문 PDF ↗</a>' if pdf else f'<a class="btn" href="/docs/{d["id"]}/#orig">원문</a>'}</div>
</article>""")
        secs.append(f'<section data-sec="{e(c)}"><h2 class="sec">{e(c)} <small style="color:var(--sub);font-weight:600">{len(ds)}</small></h2><div class="grid">{"".join(cards)}</div></section>')

    rel = "".join(f'<tr><td>{e(r["title"])}</td><td style="white-space:nowrap;text-align:right">'
                  f'<a class="btn" href="/files/{r["key"]}" download="{e(r["name"])}">⬇ {r["ext"].upper()} ({size(r["size"])})</a></td></tr>'
                  for r in cat["related"])
    total_pages = sum(int("".join(ch for ch in v if ch.isdigit()) or 0) for v in labels.values())
    hints = ["생계급여", "부양의무자", "소득인정액", "긴급지원", "기초연금", "장애인연금", "주거급여", "통합돌봄"]
    page = f"""{head(SITE, "2026년 보건복지 사업안내·지침 본문 검색과 원문 내려받기")}
<body>{TOPBAR}
<div class="hero" id="home"><div class="wrap">
<h1>2026 복지 사업안내·지침,<br>한 곳에서 찾고 바로 읽기</h1>
<p>사업안내 {len(docs)}종 · 본문 {total_pages:,}쪽을 검색하고, 텍스트로 읽은 뒤 원문으로 확인하세요.</p>
<form class="search" id="qform" role="search"><input id="q" type="search" placeholder="찾을 낱말 (예: 부양의무자, 재산 소득환산)" aria-label="검색어" autocomplete="off"><button>검색</button></form>
<div class="hint">자주 찾는 말: {"".join(f'<button type="button" data-q="{h}">{h}</button>' for h in hints)}</div>
</div></div>
<main class="wrap">
<div id="found"></div>
<div class="chips" role="group" aria-label="분야">{"".join(chips)}</div>
<p class="empty" style="padding:0">문서 <b id="count">{len(docs)}</b>종 · 제목을 누르면 <b>텍스트</b>가, 원문 버튼을 누르면 <b>PDF</b>가 열립니다.</p>
{"".join(secs)}
<h2 class="sec">관련자료 (계산기·엑셀)</h2>
<p class="empty" style="padding:0 0 .6rem">각 지역·개인이 만들어 배포한 참고용 계산기입니다. 결과는 반드시 지침 원문으로 확인하세요.</p>
<table class="rel">{rel}</table>
</main>
<script>
(() => {{ const c = new URLSearchParams(location.search).get("cat");
  if (c) addEventListener("DOMContentLoaded", () => document.querySelector(`.chip[data-cat="${{CSS.escape(c)}}"]`)?.click()); }})();
</script>
{FOOT}"""
    (PUB / "index.html").write_text(page, encoding="utf-8")


def copy_files(cat):
    dst = PUB / "files"
    dst.mkdir(parents=True, exist_ok=True)
    items = [f for d in cat["docs"] for f in d["files"] + d["errata"]] + cat["related"]
    keep = {f["key"] for f in items}
    for f in items:
        t = dst / f["key"]
        if not t.exists() or t.stat().st_size != f["size"]:
            shutil.copyfile(f["src"], t)
    for t in dst.iterdir():
        if t.name not in keep:
            t.unlink()


def main():
    cat = json.loads((ROOT / "data" / "catalog.json").read_text(encoding="utf-8"))
    for sub in ("docs", "assets", "pagefind"):
        shutil.rmtree(PUB / sub, ignore_errors=True)
    shutil.copytree(ROOT / "web" / "assets", PUB / "assets")
    copy_files(cat)
    labels = {}
    for d in cat["docs"]:
        txt = json.loads((ROOT / "data" / "text" / f"{d['id']}.json").read_text(encoding="utf-8"))
        labels[d["id"]] = doc_pages(d, txt)
    home(cat, labels)
    (PUB / "404.html").write_text(f'{head("페이지 없음 | " + SITE)}<body>{TOPBAR}<main class="wrap"><h1>페이지를 찾을 수 없습니다</h1><p><a class="btn pri" href="/">처음으로</a></p></main>{FOOT}', encoding="utf-8")
    print("built", len(cat["docs"]), "docs")


if __name__ == "__main__":
    main()
