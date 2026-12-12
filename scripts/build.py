"""catalog.json + data/text + data/struct + public/pages → public/ 정적 사이트.

문서마다:
  /docs/<id>/            문서 홈 (표지·목차·바로가기)
  /docs/<id>/read/<k>    읽기 모드 (목차 단위로 본문을 다시 배치) — data/struct/<id>.json 이 있을 때
  /docs/<id>/text/[pN]   텍스트 보기 (쪽 단위, 검색 색인 대상)
  /docs/<id>/view        원문 낱장 보기 — public/pages/<id>/ 가 있을 때

--target ksw --out <kswelfare>/wf2026/guide : 복지업무 길잡이(kswelfare)의 /guide/ 아래로 빌드한다.
  링크는 실제 .html 파일 주소로, 원본 파일·쪽 이미지는 2026alljh.web.app 에서 불러온다.
  길잡이에 이미 있는 자료·합칠 문서·허브 배정은 data/ksw_map.json 에서 정한다.
"""
import argparse, html, json, re, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUB = ROOT / "public"
PAGES = ROOT / "public" / "pages"  # 쪽 이미지(pages.py가 만듦). kswelfare 빌드에서도 여기서 확인한다
PER = 50  # 텍스트 보기 한 HTML에 담는 쪽 수
SITE = "2026 복지 사업안내·지침 모음"
e = html.escape

# ── 빌드 대상 (기본: 2026alljh 단독 사이트) ─────────────────────────────
KSW = None  # --target ksw 일 때 data/ksw_map.json 내용

# 분야별 색·아이콘
CAT = {
    "노인·통합돌봄": ("#f76707", "#ffa94d", "👵"),
    "장애인": ("#7048e8", "#b197fc", "♿"),
    "기초생활보장": ("#1c7ed6", "#74c0fc", "🏠"),
    "차상위·긴급복지": ("#e03131", "#ff8787", "🆘"),
    "의료급여·건강": ("#0ca678", "#63e6be", "🏥"),
    "아동·보육·가족": ("#f59f00", "#ffd43b", "🧒"),
    "자활·자산형성": ("#37b24d", "#8ce99a", "🌱"),
    "시설·법인": ("#4263eb", "#91a7ff", "🏢"),
    "전달체계·공통업무": ("#1098ad", "#66d9e8", "🔗"),
    "정책·예산·기타": ("#d6336c", "#faa2c1", "📊"),
}
DEF = ("#495057", "#adb5bd", "📘")


def colors(cat):
    return CAT.get(cat, DEF)


def size(n):
    return f"{n/1048576:.1f}MB" if n >= 1048576 else f"{max(1, n//1024)}KB"


def head(title, desc="", cat=None, extra=""):
    c1, c2, _ = colors(cat) if cat else ("#1f5fbf", "#4dabf7", "")
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc or SITE)}">
<meta name="theme-color" content="{c1}">
<link rel="preload" href="/assets/fonts/Freesentation-4Regular.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/assets/fonts/Freesentation-8ExtraBold.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/assets/style.css">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>📘</text></svg>">
<style>:root{{--c:{c1};--c2:{c2}}}</style>{su_script()}{extra}
</head>"""


def topbar(d=None):
    doc = ""
    if d:
        doc = (f'<span class="tb-sep">›</span><a class="tb-doc" href="/docs/{d["id"]}/">{e(short(d["title"]))}</a>')
    brand = ('<a class="brand" href="/index.html">복지업무 길잡이</a><span class="tb-sep">›</span>'
             '<a class="tb-doc tb-guide" href="/">지침 모음</a>' if KSW else '<a class="brand" href="/"><b>2026</b> 복지 사업안내·지침</a>')
    pilot = ('<p class="pilot" role="note">시범운영 사이트입니다. 12월 31일 이후 예고 없이 폐쇄·변경될 수 있습니다.</p>' if KSW else "")
    tour = ('<a class="tb-tour" href="#tour"><span aria-hidden="true">👋</span>둘러보기</a>' if KSW else "")
    return f"""<header class="top"><div class="wrap">
{brand}{doc}{tour}<span class="sp"></span>
<a class="tb-search" href="/#q" title="전체 검색" aria-label="전체 검색">🔍</a>
<button class="fsbtn" data-fs="-1" title="글자 작게" aria-label="글자 작게">가-</button>
<button class="fsbtn" data-fs="1" title="글자 크게" aria-label="글자 크게">가+</button>
</div>{pilot}</header>"""


FOOT = """<footer class="wrap">각 부처·기관이 배포한 사업안내·지침을 모아 본문과 원문을 함께 제공합니다.<br>
텍스트·읽기 모드는 원문에서 자동으로 뽑아 다시 배치한 것이라 표·그림이 어긋날 수 있으니, 업무 판단은 반드시 원문으로 확인하세요.</footer>
<button class="totop" aria-label="맨 위로">↑</button><div class="toast" role="status"></div>
<script src="/assets/app.js" defer></script></body></html>"""


def short(t, n=28):
    return t if len(t) <= n else t[: n - 1] + "…"


def pdf_of(d):
    return next((f for f in d["files"] if f["ext"] == "pdf"), None)


def badges(d, label=None):
    _, _, icon = colors(d["category"])
    b = [f'<span class="badge cat">{icon} {e(d["category"])}</span>']
    if d["year"] == 2025:
        b.append('<span class="badge old">2025년 자료</span>')
    if d["errata"]:
        b.append('<span class="badge warn">정오표 있음</span>')
    fm = "·".join(dict.fromkeys(f["ext"].upper() for f in d["files"]))
    b.append(f'<span class="badge">{fm}</span>')
    if label:
        b.append(f'<span class="badge">{e(label)}</span>')
    return " ".join(b)


def dl_buttons(d, cls="btn"):
    out = []
    for f in d["files"]:
        out.append(f'<a class="{cls}" href="/files/{f["key"]}" download="{e(f["name"])}">⬇ 전체 {f["ext"].upper()} <small>({size(f["size"])})</small></a>')
    for f in d["errata"]:
        out.append(f'<a class="{cls} warn" href="/files/{f["key"]}" download="{e(f["name"])}">⬇ 정오표 ({f["ext"].upper()})</a>')
    for label, files in ALIAS_FILES.get(d["id"], []):  # 이 문서로 합친 다른 판
        for f in files:
            out.append(f'<a class="{cls}" href="/files/{f["key"]}" download="{e(f["name"])}">⬇ {e(label)} {f["ext"].upper()} <small>({size(f["size"])})</small></a>')
    return "".join(out)


ALIAS_FILES = {}  # 대상 문서 id → [(표시, 파일들)]


def text_href(d_id, n=None):
    """텍스트 보기에서 n쪽 위치"""
    if n is None:
        return f"/docs/{d_id}/text/"
    k = (n - 1) // PER + 1
    return f"/docs/{d_id}/text/" + ("" if k == 1 else f"p{k}") + f"#p-{n}"


# ── kswelfare(/guide/) 주소 바꾸기 ─────────────────────────────────────
def kurl(u):
    """2026alljh 사이트 주소(/docs/…, /files/…)를 kswelfare /guide/ 주소로 바꾼다. 기본 대상에서는 그대로."""
    if not KSW or not u.startswith("/"):
        return u
    path, sep, h = u.partition("#")
    h = sep + h
    if re.match(r"/(files|pages)/", path):
        return KSW["asset"] + path + h
    m = re.match(r"/docs/(d\d{3})/(.*)$", path)
    if m:
        did, rest = m.groups()
        if did in KSW["alias"]:
            did = KSW["alias"][did]["to"]
        mg = KSW["merge"].get(did)
        if mg and (rest or did == "d062"):  # 길잡이에 본문이 있는 자료: 본문 주소는 길잡이 앱으로
            pm = re.search(r"#p-(\d+)", h)
            return mg["app"] + (mg["anchor"].format(p=int(pm.group(1))) if pm and mg["anchor"] else "")
        if rest == "":
            rest = "index.html"
        elif rest == "text/":
            rest = "text/index.html"
        elif not rest.endswith(".html"):
            rest += ".html"
        return f"/guide/docs/{did}/{rest}{h}"
    if path in ("/", ""):
        return "/guide/index.html" + h
    if path.startswith(("/assets/", "/pagefind/")):
        return "/guide" + path + h
    return u


def kfix(html_text):
    return re.sub(r'((?:href|src)=")(/[^"]*)"', lambda m: m.group(1) + kurl(m.group(2)) + '"', html_text)


def su_script():
    """브라우저 쪽 주소 바꾸기 함수 SU(url). 화면 스크립트(view·app·chat)가 쓴다."""
    if not KSW:
        return "<script>window.SU=u=>u</script>"
    cfg = json.dumps({"a": KSW["asset"], "m": KSW["merge"], "al": {k: v["to"] for k, v in KSW["alias"].items()}}, ensure_ascii=False)
    return ("<script>window.PF_BASE='/guide/';(()=>{const C=" + cfg + ";window.SU=u=>{if(!u||u[0]!=='/')return u;"
            "let[p,h='']=u.split(/(?=#)/);if(/^\\/(files|pages)\\//.test(p))return C.a+p+h;"
            "const m=p.match(/^\\/docs\\/(d\\d{3})\\/(.*)$/);if(m){let d=C.al[m[1]]||m[1],r=m[2];const g=C.m[d];"
            "if(g&&(r||d==='d062')){const q=h.match(/#p-(\\d+)/);return g.app+(q&&g.anchor?g.anchor.replace(/\\{p(:03d)?\\}/,(x,z)=>z?String(q[1]).padStart(3,'0'):q[1]):'');}"
            "r=r===''?'index.html':r==='text/'?'text/index.html':/\\.html$/.test(r)?r:r+'.html';return '/guide/docs/'+d+'/'+r+h;}"
            "if(p==='/'||p==='')return '/guide/index.html'+h;if(/^\\/(assets|pagefind)\\//.test(p))return '/guide'+p+h;return u;};})()</script>"
            + '<script src="/shared/tour.js" defer></script>')


# ── 읽기 모드 구조 ─────────────────────────────────────────────────────
def load_struct(d_id):
    p = ROOT / "data" / "struct" / f"{d_id}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def norm(s):
    return re.sub(r"[\s·･.\-()0-9ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]", "", s)


def plan_sections(st):
    """목차 항목마다 읽기 모드 위치(구간 번호, 앵커)를 정하고, 구간(맨 위 단계 항목) 목록을 만든다."""
    blocks, toc = st["blocks"], st["toc"]
    if not toc:
        return [], []
    top = min(t["lv"] for t in toc)
    # 목차 항목 → 블록 번호 (같은 쪽의 비슷한 제목, 없으면 그 쪽 첫 블록)
    first_on_page = {}
    for i, b in enumerate(blocks):
        first_on_page.setdefault(b["p"], i)
    pos = []
    cursor = 0
    for t in toc:
        target = None
        key = norm(t["t"])[:10]
        for i in range(cursor, len(blocks)):
            b = blocks[i]
            if b["p"] > t["p"] + 1:
                break
            if b["p"] >= t["p"] - 1 and b["k"].startswith("h") and key and key in norm(b["t"]):
                target = i
                break
        if target is None:
            target = next((first_on_page[p] for p in range(t["p"], t["p"] + 5) if p in first_on_page), cursor)
        target = max(target, cursor)
        pos.append(target)
        cursor = target
    # 구간: 맨 위 단계 항목에서 시작. 첫 항목 앞부분은 '앞부분' 구간.
    starts = [(i, pos[i]) for i, t in enumerate(toc) if t["lv"] == top]
    sections = []
    if starts and starts[0][1] > 0:
        sections.append({"title": "앞부분 (표지·차례·개정사항)", "from": 0, "toc": None})
    for i, bi in starts:
        sections.append({"title": toc[i]["t"], "from": bi, "toc": i})
    for k, s in enumerate(sections):
        s["to"] = sections[k + 1]["from"] if k + 1 < len(sections) else len(blocks)
    # 목차 항목 → (구간 번호, 앵커)
    entries = []
    for i, t in enumerate(toc):
        bi = pos[i]
        k = next(k for k, s in enumerate(sections) if s["from"] <= bi < s["to"] or (k == len(sections) - 1))
        entries.append({"lv": t["lv"] - top + 1, "t": t["t"], "p": t["p"], "sec": k + 1, "anchor": f"b{bi}"})
    return sections, entries


def cell(c):
    return e(c).replace("\n", "<br>")


def render_blocks(blocks, a, b, d_id, has_pages):
    out, last_p = [], None
    for i in range(a, b):
        x = blocks[i]
        if x["p"] != last_p:
            last_p = x["p"]
            link = f"/docs/{d_id}/view#{x['p']}" if has_pages else text_href(d_id, x["p"])
            out.append(f'<a class="pgmark" id="pg-{x["p"]}" href="{link}" title="원문 {x["p"]}쪽 보기">{x["p"]}쪽</a>')
        k = x["k"]
        if k == "table":
            rows = x["rows"]
            w = max(len(r) for r in rows)
            trs = []
            for ri, r in enumerate(rows):
                r = r + [""] * (w - len(r))
                tag = "th" if ri == 0 else "td"
                trs.append("<tr>" + "".join(f"<{tag}>{cell(c)}</{tag}>" for c in r) + "</tr>")
            out.append(f'<div class="tw" id="b{i}"><table>{"".join(trs)}</table></div>')
        elif k.startswith("h"):
            lv = int(k[1])
            out.append(f'<h{lv + 1} class="rh rh{lv}" id="b{i}">{e(x["t"])}</h{lv + 1}>')
        elif k == "li":
            t = x["t"]
            m = re.match(r"^\s*(\S{1,3}?)[\s]", t)
            depth = 2 if re.match(r"^\s*[-–·∙ⓐ-ⓩ*]", t) else (3 if t.lstrip().startswith(("※", "☞", "*")) else 1)
            cls = {1: "li", 2: "li sub", 3: "li note"}[depth]
            out.append(f'<p class="{cls}" id="b{i}">{e(t)}</p>')
        elif k == "small":
            out.append(f'<p class="small" id="b{i}">{e(x["t"])}</p>')
        else:
            out.append(f'<p id="b{i}">{e(x["t"])}</p>')
    return "".join(out)


def toc_tree(entries, d_id, current=None, compact=False):
    if not entries:
        return ""
    items = []
    for t in entries:
        if compact and t["lv"] > 2:
            continue
        on = " on" if current and t["sec"] == current else ""
        items.append(f'<li class="lv{t["lv"]}{on}"><a href="/docs/{d_id}/read/{t["sec"]}#{t["anchor"]}">'
                     f'<span class="tt">{e(t["t"])}</span><span class="tp">{t["p"]}</span></a></li>')
    return f'<ol class="tree">{"".join(items)}</ol>'


# ── 페이지 생성 ───────────────────────────────────────────────────────
def doc_hero(d, sub, label):
    c1, c2, icon = colors(d["category"])
    return f"""<section class="dhero"><div class="wrap">
<div class="dh-icon" aria-hidden="true">{icon}</div>
<div class="meta">{badges(d, label)}</div>
<h1>{e(d['title'])}</h1>
{sub}
</div></section>"""


# ── 첫 화면 "한눈에 보기" (data/hero/<id>.json) ──────────────────────────
HERO_SECS = [("criteria", "✅ 선정기준"), ("support", "🎁 지원내용"), ("flow", "🔀 업무흐름도"),
             ("roles", "👥 담당공무원의 역할"), ("cautions", "⚠️ 업무 유의사항"), ("contacts", "☎ 문의처")]


def load_hero(d_id):
    p = ROOT / "data" / "hero" / f"{d_id}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def hero_board(d_id, hb, unit):
    def pg(it):
        p = it.get("p")
        return f' <a class="hp" href="{text_href(d_id, p)}" title="원문 {p}{unit} 텍스트로">{p}{unit}</a>' if p else ""

    def items(key):
        return "".join(f"<li>{e(it['t'])}{pg(it)}</li>" for it in hb.get(key, []))

    secs = {k: t for k, t in HERO_SECS}
    have = [k for k, _ in HERO_SECS if hb.get(k)]
    chips = "".join(f'<a href="#h-{k}">{secs[k]}</a>' for k in have) + '<a href="#toc">📑 본문 목차</a>'
    out = [f'<section class="hboard" id="hero" aria-label="한눈에 보기"><div class="hb-top"><h2>한눈에 보기</h2>'
           f'<p class="hb-sum">{e(hb.get("summary", ""))}</p><nav class="hb-chips">{chips}</nav>'
           f'<p class="hb-note">지침 본문을 요약한 것입니다. 쪽 번호를 누르면 원문 텍스트로 가니, 업무 처리 전에 꼭 원문을 확인하세요.</p></div>']
    two = []
    for k in ("criteria", "support"):
        if hb.get(k):
            two.append(f'<section class="hcard" id="h-{k}"><h3>{secs[k]}</h3><ul class="hlist">{items(k)}</ul></section>')
    if two:
        out.append(f'<div class="hb-two">{"".join(two)}</div>')
    if hb.get("flow"):
        steps = "".join(
            f'<li class="fstep"><span class="fn">{i}</span><div><b>{e(it.get("step", ""))}</b>'
            + (f'<span class="fwho">{e(it["who"])}</span>' if it.get("who") else "")
            + f'<p>{e(it.get("d", ""))}{pg(it)}</p></div></li>'
            for i, it in enumerate(hb["flow"], 1))
        out.append(f'<section class="hcard" id="h-flow"><h3>{secs["flow"]}</h3><ol class="flow">{steps}</ol></section>')
    if hb.get("roles"):
        cards = "".join(
            f'<div class="role"><h4>{e(it.get("who", ""))}{pg(it)}</h4><ul>'
            + "".join(f"<li>{e(x)}</li>" for x in it.get("items", [])) + "</ul></div>"
            for it in hb["roles"])
        out.append(f'<section class="hcard" id="h-roles"><h3>{secs["roles"]}</h3><div class="roles">{cards}</div></section>')
    if hb.get("cautions"):
        out.append(f'<section class="hcard warnc" id="h-cautions"><h3>{secs["cautions"]} '
                   f'<small>{len(hb["cautions"])}가지</small></h3><ol class="cautions">{items("cautions")}</ol></section>')
    if hb.get("contacts"):
        def tel(t):
            return " · ".join(f'<a href="tel:{re.sub(r"[^0-9]", "", x)}">{e(x.strip())}</a>'
                              for x in re.split(r"[,/]", t) if x.strip())
        rows = "".join(f'<tr><td>{e(it.get("org", ""))}</td><td>{e(it.get("topic", ""))}</td>'
                       f'<td class="tel">{("팩스 " + e(it.get("tel", ""))) if it.get("fax") else tel(it.get("tel", ""))}</td><td>{pg(it)}</td></tr>' for it in hb["contacts"])
        out.append(f'<section class="hcard" id="h-contacts"><h3>{secs["contacts"]}</h3><div class="tw"><table class="ctab">'
                   f'<thead><tr><th>기관·부서</th><th>업무</th><th>전화</th><th>근거</th></tr></thead><tbody>{rows}</tbody></table></div></section>')
    out.append("</section>")
    return "".join(out)


def doc_nav(d, active, has_read, has_pages, has_hero=False):
    tabs = [("home", f"/docs/{d['id']}/", "🏠 문서 홈")]
    if has_hero:
        tabs = [("home", f"/docs/{d['id']}/#hero", "🏠 한눈에 보기"), ("toc", f"/docs/{d['id']}/#toc", "📑 본문 목차")]
    if has_read:
        tabs.append(("read", f"/docs/{d['id']}/read/1", "📖 읽기 모드"))
    tabs.append(("text", f"/docs/{d['id']}/text/", "📝 텍스트"))
    if has_pages:
        tabs.append(("view", f"/docs/{d['id']}/view", "🖼 원문 낱장"))
    return '<nav class="dtabs wrap" aria-label="보기 방식">' + "".join(
        f'<a href="{h}" class="{"on" if k == active else ""}">{t}</a>' for k, h, t in tabs) + "</nav>"


def write(path, html_text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(kfix(html_text) if KSW else html_text, encoding="utf-8")


def build_doc(d, txt, st):
    d_id = d["id"]
    out = PUB / "docs" / d_id
    pdf = pdf_of(d)
    unit = txt["unit"]
    pages = txt["pages"]
    total = len(pages)
    scanned = sum(len(p) for p in pages) == 0
    ocr = set(txt.get("ocr_pages", []))
    has_pages = (PAGES / d_id / "1.webp").exists()
    sections, entries = plan_sections(st) if st else ([], [])
    has_read = bool(sections)
    label = ("스캔본" if scanned else f"{total}{unit}") + (" · OCR" if ocr else "")
    errata = ('<div class="notice">이 문서에는 <b>정오표</b>가 있습니다. 바뀐 내용은 정오표 파일로 확인하세요.</div>'
              if d["errata"] else "")

    # 1) 문서 홈
    quick = []
    if has_read:
        quick.append(f'<a class="qcard" href="/docs/{d_id}/read/1"><b>📖 읽기 모드</b><span>목차대로 본문을 보기 좋게 다시 배치</span></a>')
    quick.append(f'<a class="qcard" href="/docs/{d_id}/text/"><b>📝 텍스트 보기</b><span>원문 쪽 순서 그대로, 쪽마다 텍스트</span></a>')
    if has_pages:
        quick.append(f'<a class="qcard" href="/docs/{d_id}/view"><b>🖼 원문 낱장</b><span>원문을 한 쪽씩 넘겨 보고 쪽별 PDF 내려받기</span></a>')
    quick.append(f'<a class="qcard" href="#dl"><b>⬇ 전체 내려받기</b><span>{" · ".join(dict.fromkeys(f["ext"].upper() for f in d["files"]))} 원본 파일</span></a>')
    cover = (f'<img class="cover" src="/pages/{d_id}/1.webp" alt="{e(d["title"])} 표지" loading="lazy">' if has_pages else "")
    hb = load_hero(d_id)
    board = hero_board(d_id, hb, unit) if hb else ""
    if has_read:
        toc_html = f'<section class="card2" id="toc"><h2 class="h2c">📑 본문 목차</h2>{toc_tree(entries, d_id)}</section>'
    else:
        parts = (total + PER - 1) // PER
        toc_html = ('<section class="card2" id="toc"><h2 class="h2c">📑 쪽 구간</h2><div class="parts">' +
                    "".join(f'<a href="{text_href(d_id, (k - 1) * PER + 1)}">{(k - 1) * PER + 1}–{min(k * PER, total)}{unit}</a>'
                            for k in range(1, parts + 1)) + '</div><p class="muted">이 문서는 목차를 자동으로 만들지 못해 쪽 구간으로 보여 줍니다.</p></section>')
    mg = KSW["merge"].get(d_id) if KSW else None
    if mg:  # 길잡이에 본문 화면이 이미 있는 자료: 문서 홈(한눈에 보기)만 만들고 본문은 길잡이 앱으로
        has_read = has_pages = False
        quick = [f'<a class="qcard" href="{mg["app"]}"><b>📘 본문 보기</b><span>복지업무 길잡이 「{e(mg["name"])}」 화면 (목차·검색·원문)</span></a>',
                 quick[-1]]
        toc_html = (f'<section class="card2" id="toc"><h2 class="h2c">📑 본문</h2><p>이 지침의 본문은 복지업무 길잡이의 '
                    f'「{e(mg["name"])}」 화면에 목차·검색·원문 쪽과 함께 정리되어 있습니다. 위 요약의 쪽 번호도 그 화면의 해당 쪽으로 연결됩니다.</p>'
                    f'<p><a class="btn pri" href="{mg["app"]}">본문 열기 →</a></p></section>')
        cover = ""
    sub = f'<div class="dh-acts">{"".join(quick[:1]).replace("qcard", "btn big white")}{dl_buttons(d, "btn big ghost")}</div>'
    write(out / "index.html", f"""{head(d['title'] + ' | ' + SITE, d['title'] + ' — 목차, 읽기 모드, 텍스트, 원문', d['category'])}
<body class="dochome">{topbar(d)}{doc_hero(d, sub, label)}{doc_nav(d, "home", has_read, has_pages, bool(hb))}
<main class="wrap dh-main" id="dochome" data-id="{d_id}" data-per="{PER}">
{errata}{board}
<div class="dh-grid"><div>{toc_html}</div>
<aside><div class="quick">{"".join(quick)}</div>{cover}
<section class="card2" id="dl"><h2 class="h2c">⬇ 원본 내려받기</h2><div class="dl">{dl_buttons(d)}</div></section></aside></div>
</main>{FOOT}""")
    if mg:
        return label, False

    # 2) 읽기 모드
    if has_read:
        blocks = st["blocks"]
        for k, s in enumerate(sections, 1):
            body = render_blocks(blocks, s["from"], s["to"], d_id, has_pages)
            prev = (f'<a class="btn" href="/docs/{d_id}/read/{k - 1}">← {e(short(sections[k - 2]["title"], 22))}</a>'
                    if k > 1 else "<span></span>")
            nxt = (f'<a class="btn pri" href="/docs/{d_id}/read/{k + 1}">{e(short(sections[k]["title"], 22))} →</a>'
                   if k < len(sections) else "<span></span>")
            write(out / "read" / f"{k}.html", f"""{head(s['title'] + ' — ' + d['title'] + ' | ' + SITE, d['title'] + ' 읽기 모드', d['category'])}
<body class="reading">{topbar(d)}
<div class="rbar"><div class="wrap">
<button class="rb-toc" type="button" aria-label="목차 열기">☰ 목차</button>
<b class="rb-title">{e(s['title'])}</b><span class="sp"></span>
<button class="rb-set" type="button" aria-label="읽기 설정">⚙ 설정</button>
<div class="rb-tools" role="group" aria-label="읽기 설정">
<button data-r="fs" data-v="-1" title="글자 작게">가-</button><button data-r="fs" data-v="1" title="글자 크게">가+</button>
<button data-r="lh" title="줄 간격">↕ 줄간격</button>
<button data-r="w" title="본문 폭">↔ 폭</button>
<button data-r="col" title="1단/2단">▥ 단</button>
<button data-r="theme" title="화면 색">◐ 색</button>
<button data-r="pg" title="쪽 번호 표시">#쪽</button>
</div></div></div>
<div class="rwrap">
<nav class="rtoc" aria-label="목차"><div class="rtoc-h"><a href="/docs/{d_id}/">🏠 문서 홈</a></div>{toc_tree(entries, d_id, current=k)}</nav>
<main class="rmain" id="read" data-id="{d_id}">
<article class="rart">
<div class="rhead"><span class="badge cat">{colors(d['category'])[2]} {e(d['category'])}</span><h1>{e(s['title'])}</h1>
<p class="muted">{e(d['title'])} · {blocks[s['from']]['p'] if s['from'] < len(blocks) else 1}–{blocks[s['to'] - 1]['p'] if s['to'] > s['from'] else ''}쪽 · 원문에서 자동으로 다시 배치한 화면입니다. <a href="{f'/docs/{d_id}/view#{blocks[s["from"]]["p"]}' if has_pages else text_href(d_id, blocks[s['from']]['p'])}">원문으로 확인</a></p></div>
{body}
</article>
<div class="pager">{prev}{nxt}</div>
</main></div>
<script src="/assets/read.js" defer></script>{FOOT}""")

    # 3) 텍스트 보기 (검색 색인 대상)
    nparts = 1 if scanned else (total + PER - 1) // PER
    for k in range(1, nparts + 1):
        s0, t0 = (k - 1) * PER + 1, min(k * PER, total)
        rng = f"{s0}–{t0}{unit}"
        parts = ""
        if nparts > 1:
            parts = '<nav class="parts" aria-label="구간">' + "".join(
                f'<a href="/docs/{d_id}/text/{"" if i == 1 else "p" + str(i)}" class="{"on" if i == k else ""}">{(i-1)*PER+1}–{min(i*PER, total)}</a>'
                for i in range(1, nparts + 1)) + "</nav>"
        if scanned:
            body = '<div class="notice">이 문서는 스캔 이미지로 되어 있어 텍스트를 뽑을 수 없습니다. 원문으로 확인하세요.</div>'
            toc = ""
        else:
            secs, links = [], []
            for n in range(s0, t0 + 1):
                p = pages[n - 1]
                view = ""
                if has_pages:
                    view = f'<a data-pagefind-ignore href="/docs/{d_id}/view#{n}">원문 {n}쪽</a>'
                elif txt["source"] == "pdf" and pdf:
                    view = f'<a data-pagefind-ignore href="/files/{pdf["key"]}#page={n}" target="_blank" rel="noopener">원문 {n}쪽 ↗</a>'
                if n in ocr:
                    view += '<span class="ocr" data-pagefind-ignore title="스캔 이미지를 글자 인식(OCR)으로 읽은 쪽">OCR</span>'
                text = (f"<pre>{e(p)}</pre>" if len(p) >= 30 else
                        (f"<pre>{e(p)}</pre>" if p else "") +
                        '<p class="none">이 쪽에는 글자가 거의 없습니다(표지·그림·표 이미지일 수 있음). 원문으로 확인하세요.</p>')
                secs.append(f'<section class="page"><h3 id="p-{n}"><span class="n">{n}{unit}</span>{view}'
                            f'<button data-pagefind-ignore type="button" data-copy="p-{n}">링크 복사</button></h3>{text}</section>')
                links.append(f'<a href="#p-{n}">{n}</a>')
            body = "".join(secs)
            if ocr:
                body = ('<div class="notice" data-pagefind-ignore>' + ('이 문서는 스캔 이미지라서' if len(ocr) >= total * 0.95 else f'글자가 깨진 일부 쪽({len(ocr)}{unit})은') + ' <b>글자 인식(OCR)</b>으로 텍스트를 만들었습니다. '
                        '글자가 틀리거나 빠진 곳이 많을 수 있으니 반드시 원문으로 확인하세요.</div>') + body
            toc = f'<nav class="toc" aria-label="{unit} 목차"><b>{rng}</b>{"".join(links)}</nav>'
        pager = ""
        if nparts > 1:
            pv = f'<a class="btn" href="/docs/{d_id}/text/{"" if k == 2 else "p" + str(k - 1)}">← 앞 {PER}{unit}</a>' if k > 1 else "<span></span>"
            nx = f'<a class="btn pri" href="/docs/{d_id}/text/p{k + 1}">다음 {PER}{unit} →</a>' if k < nparts else "<span></span>"
            pager = f'<div class="pager">{pv}{nx}</div>'
        doc_title = f"{d['title']} ({rng})" if nparts > 1 else d["title"]
        tools = "" if scanned else f"""<div class="tools">
<form id="jumpform"><input id="jump" type="number" min="1" max="{total}" inputmode="numeric" placeholder="{unit} 번호" aria-label="{unit} 번호로 이동"> <button class="btn">이동</button></form>
<form id="findform" style="display:flex;gap:.5rem;flex:1"><input id="find" class="find" type="search" placeholder="이 문서 안에서 찾기 (예: 소득인정액)" aria-label="이 문서 안에서 찾기"><button class="btn pri">찾기</button></form>
</div><div id="findout"></div>"""
        write(out / "text" / ("index.html" if k == 1 else f"p{k}.html"), f"""{head(doc_title + ' 텍스트 | ' + SITE, d['title'] + ' 본문 텍스트', d['category'])}
<body data-unit="{unit}">{topbar(d)}{doc_nav(d, "text", has_read, has_pages)}
<main class="wrap" id="doc" data-id="{d_id}" data-per="{PER}" data-total="{total}">
<div class="dochead"><div class="meta">{badges(d, label)}</div><h1>{e(d['title'])} <small>텍스트 · {rng}</small></h1>{tools}{parts}</div>
{errata}
<div class="layout">{toc}<div>
<div data-pagefind-body data-pagefind-meta="title:{e(doc_title)}" data-pagefind-filter="doc:{d_id}">
<span data-pagefind-ignore data-pagefind-filter="분야" hidden>{e(d['category'])}</span>{body}</div>
{pager}
</div></div></main>{FOOT}""")

    # 4) 원문 낱장
    if has_pages:
        n_img = len(list((PAGES / d_id).glob("t*.webp")))
        # 쪽 → 읽기 모드 구간 (원문 보다가 읽기 모드로 넘어갈 때)
        sec_of = {}
        if has_read:
            for k, s in enumerate(sections, 1):
                for i in range(s["from"], s["to"]):
                    sec_of.setdefault(st["blocks"][i]["p"], k)
        write(out / "view.html", f"""{head('원문 낱장 — ' + d['title'] + ' | ' + SITE, d['title'] + ' 원문 쪽별 보기', d['category'])}
<body class="viewer">{topbar(d)}{doc_nav(d, "view", has_read, has_pages)}
<main class="wrap" id="view" data-id="{d_id}" data-n="{n_img}" data-per="{PER}" data-pdf="{kurl('/files/' + pdf['key']) if pdf else ''}">
<div class="vbar">
<button class="btn" data-go="-1" aria-label="앞 쪽">◀</button>
<form id="vjump"><input id="vnum" type="number" min="1" max="{n_img}" inputmode="numeric" aria-label="쪽 번호"> <span class="muted">/ {n_img}쪽</span></form>
<button class="btn" data-go="1" aria-label="다음 쪽">▶</button>
<span class="sp"></span>
<button class="btn" id="vfit" title="화면 맞춤 바꾸기">⤢ 맞춤</button>
<a class="btn" id="vtext">📝 이 쪽 텍스트</a>
{f'<a class="btn" id="vread">📖 읽기 모드</a>' if has_read else ''}
{'<a class="btn pri" id="vpdf" target="_blank" rel="noopener">📄 PDF에서 이 쪽 열기</a>' if pdf else ''}
{f'<a class="btn" href="/files/{pdf["key"]}" download="{e(pdf["name"])}">⬇ 전체 PDF <small>({size(pdf["size"])})</small></a>' if pdf else ''}
</div>
<div class="vstage"><img id="vimg" alt="원문 쪽 이미지"></div>
<div class="vthumbs" id="vthumbs" aria-label="쪽 썸네일"></div>
</main>
<script>window.SEC_OF={json.dumps(sec_of)};</script>
<script src="/assets/view.js" defer></script>{FOOT}""")
    return label, has_pages


def home(cat, info):
    docs = cat["docs"]
    cats = [c for c in cat["categories"] if c in CAT]
    counts = {c: sum(1 for d in docs if d["category"] == c) for c in cats}
    tiles = [f'<button class="tile on" data-cat="전체" style="--c:#1f5fbf;--c2:#4dabf7" aria-pressed="true"><span class="ti">📚</span><b>전체</b><small>{len(docs)}종</small></button>']
    for c in cats:
        if counts[c]:
            c1, c2, icon = colors(c)
            tiles.append(f'<button class="tile" data-cat="{e(c)}" style="--c:{c1};--c2:{c2}" aria-pressed="false"><span class="ti">{icon}</span><b>{e(c)}</b><small>{counts[c]}종</small></button>')
    secs = []
    for c in cats:
        ds = [d for d in docs if d["category"] == c]
        if not ds:
            continue
        c1, c2, icon = colors(c)
        cards = []
        for d in ds:
            label, has_pages = info[d["id"]]
            thumb = (f'<img src="/pages/{d["id"]}/t1.webp" alt="" loading="lazy">' if has_pages
                     else f'<span class="noimg">{icon}</span>')
            cards.append(f"""<a class="dcard" href="/docs/{d['id']}/" data-cat="{e(c)}" data-title="{e(d['title'])}">
<div class="dc-thumb">{thumb}</div><div class="dc-body">
<div class="meta">{badges(d, label)}</div><h3>{e(d['title'])}</h3></div></a>""")
        secs.append(f'<section data-sec="{e(c)}" style="--c:{c1};--c2:{c2}"><h2 class="sec"><span>{icon}</span>{e(c)} <small>{len(ds)}</small></h2><div class="grid">{"".join(cards)}</div></section>')
    hints = ["생계급여", "부양의무자", "소득인정액", "긴급지원", "기초연금", "장애인연금", "주거급여", "통합돌봄"]
    total_pages = sum(int("".join(ch for ch in v[0].split("·")[0] if ch.isdigit()) or 0) for v in info.values())
    page = f"""{head(SITE, "2026년 보건복지 사업안내·지침 본문 검색, 목차별 읽기, 원문 낱장 보기")}
<body class="home">{topbar()}
<div class="hero" id="home"><div class="blob b1"></div><div class="blob b2"></div><div class="blob b3"></div><div class="wrap">
<p class="eyebrow">보건복지 사업안내·지침 {len(docs)}종 · {total_pages:,}쪽</p>
<h1>2026 복지 지침,<br><span>목차대로 읽고 원문으로 확인</span></h1>
<form class="search" id="qform" role="search"><input id="q" type="search" placeholder="찾을 낱말 (예: 부양의무자, 재산 소득환산)" aria-label="검색어" autocomplete="off"><button>검색</button></form>
<div class="hint">자주 찾는 말: {"".join(f'<button type="button" data-q="{h}">{h}</button>' for h in hints)}</div>
</div></div>
<main class="wrap">
<div id="found"></div>
<div class="tiles" role="group" aria-label="분야">{"".join(tiles)}</div>
<p class="muted">문서 <b id="count">{len(docs)}</b>종 · 문서를 누르면 목차와 읽기 모드, 원문 낱장 보기가 있는 문서 홈이 열립니다.</p>
{"".join(secs)}
</main>
<script>
(() => {{ const c = new URLSearchParams(location.search).get("cat");
  if (c) addEventListener("DOMContentLoaded", () => document.querySelector(`.tile[data-cat="${{CSS.escape(c)}}"]`)?.click()); }})();
</script>
{FOOT}"""
    write(PUB / "index.html", page)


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


def hubs_json(cat, info):
    """kswelfare 포털(제도별 허브·자료실)이 읽는 지침 목록"""
    out = []
    for d in cat["docs"]:
        hb = load_hero(d["id"]) or {}
        out.append({"id": d["id"], "t": d["title"], "cat": d["category"], "y": d["year"], "hub": KSW["hub"].get(d["id"], ""),
                    "u": kurl(f"/docs/{d['id']}/"), "n": info[d["id"]][0], "app": KSW["merge"].get(d["id"], {}).get("app", ""),
                    "sum": hb.get("summary", ""), "crit": [x["t"] for x in hb.get("criteria", [])[:2]]})
    (PUB / "hubs.json").write_text(json.dumps({"categories": [c for c in cat["categories"] if c in CAT],
                                               "icons": {c: CAT[c][2] for c in CAT}, "docs": out}, ensure_ascii=False), encoding="utf-8")


def main():
    global PUB, KSW
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", choices=["alljh", "ksw"], default="alljh")
    ap.add_argument("--out", help="--target ksw 일 때 출력 폴더 (예: C:/ai/ksswa_lab-main/wf2026/guide)")
    a = ap.parse_args()
    cat = json.loads((ROOT / "data" / "catalog.json").read_text(encoding="utf-8"))
    if a.target == "ksw":
        KSW = json.loads((ROOT / "data" / "ksw_map.json").read_text(encoding="utf-8"))
        PUB = Path(a.out or ROOT.parent / "ksswa_lab-main" / "wf2026" / "guide").resolve()
        byid = {d["id"]: d for d in cat["docs"]}
        for src, al in KSW["alias"].items():
            ALIAS_FILES.setdefault(al["to"], []).append((al["label"], byid[src]["files"]))
        cat = {**cat, "docs": [d for d in cat["docs"] if d["id"] not in KSW["alias"]]}
        shutil.rmtree(PUB, ignore_errors=True)
    for sub in ("docs", "assets", "pagefind"):
        shutil.rmtree(PUB / sub, ignore_errors=True)
    shutil.copytree(ROOT / "web" / "assets", PUB / "assets")
    if not KSW:
        copy_files(cat)
    info = {}
    for d in cat["docs"]:
        txt = json.loads((ROOT / "data" / "text" / f"{d['id']}.json").read_text(encoding="utf-8"))
        if KSW and d["id"] in KSW["merge"] and not load_hero(d["id"]):  # 요약 없는 길잡이 자료(복지서비스 책자): 문서 홈 없이 앱으로
            info[d["id"]] = (f"{len(txt['pages'])}{txt['unit']}", (PAGES / d["id"] / "1.webp").exists())
            continue
        info[d["id"]] = build_doc(d, txt, load_struct(d["id"]))
    home(cat, info)
    if KSW:
        hubs_json(cat, info)
        print("built", len(cat["docs"]), "docs →", PUB)
        return
    write(PUB / "404.html", f'{head("페이지 없음 | " + SITE)}<body>{topbar()}<main class="wrap"><h1>페이지를 찾을 수 없습니다</h1><p><a class="btn pri" href="/">처음으로</a></p></main>{FOOT}')
    print("built", len(cat["docs"]), "docs")


if __name__ == "__main__":
    main()
