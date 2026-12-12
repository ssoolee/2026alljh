"""2026 복지 사업안내·지침 챗봇 — Firebase Functions (Python).

POST https://asia-northeast3-ypwelfare.cloudfunctions.net/chat  {"messages": [{"role": "user"|"assistant", "content": "..."}]}
→ {"answer": "...", "sources": [{"doc", "page", "title", "url"}]}

검색은 functions/index.db (scripts/build_index.py로 만든 SQLite FTS5 색인)에서 하고,
Claude가 search_docs / read_pages 도구로 필요한 쪽을 찾아 읽은 뒤 근거 쪽을 밝혀 답한다.
"""
import json
import math
import re
import sqlite3
import threading
import time
from collections import defaultdict
from pathlib import Path

import anthropic
from firebase_functions import https_fn, options
from firebase_functions.params import SecretParam

API_KEY = SecretParam("ANTHROPIC_API_KEY")

MODEL = "claude-opus-5-5"
MAX_TURNS = 6            # 한 질문에서 도구를 부를 수 있는 왕복 수
PER_IP_DAY = 30          # IP당 하루 질문 수 (인스턴스별)
PER_INSTANCE_DAY = 800   # 인스턴스당 하루 질문 수
MAX_Q = 600              # 질문 글자 수
MAX_HISTORY = 10         # 앞선 대화 메시지 수

HERE = Path(__file__).resolve().parent
META = json.loads((HERE / "docs.json").read_text(encoding="utf-8"))
DOCS, PER = META["docs"], META["per"]
_db = threading.local()


def db():
    if not hasattr(_db, "c"):
        _db.c = sqlite3.connect(f"file:{HERE / 'index.db'}?mode=ro&immutable=1", uri=True, check_same_thread=False)
    return _db.c


def page_url(doc, n):
    k = math.ceil(n / PER)
    return f"/docs/{doc}/text/" + ("" if k == 1 else f"p{k}") + f"#p-{n}"


def doc_label(doc):
    d = DOCS[doc]
    old = " (2025년 자료)" if d["year"] == 2025 else ""
    return f"{d['title']}{old}"


# ── 도구 ──────────────────────────────────────────────────────────────
WORD = re.compile(r"[0-9A-Za-z가-힣]+")


def _match_expr(words, op):
    return f" {op} ".join(f'"{w}"*' for w in words)


def search_docs(query, doc_id=None, limit=6):
    words = WORD.findall(query or "")[:8]
    if not words:
        return {"error": "검색어가 비었습니다. 낱말을 띄어 써서 넣으세요."}
    if doc_id and doc_id not in DOCS:
        return {"error": f"없는 문서 번호: {doc_id}"}
    limit = max(1, min(int(limit or 6), 8))
    sql = ("SELECT doc, page, body FROM pages WHERE pages MATCH ?"
           + (" AND doc = ?" if doc_id else "") + " ORDER BY bm25(pages) LIMIT ?")
    rows = []
    for op in ("AND", "OR"):  # 모두 들어간 쪽이 없으면 하나라도 들어간 쪽
        args = [_match_expr(words, op)] + ([doc_id] if doc_id else []) + [limit]
        rows = db().execute(sql, args).fetchall()
        if rows:
            break
    return {
        "query": " ".join(words),
        "results": [
            {"doc_id": d, "title": doc_label(d), "page": p, "unit": DOCS[d]["unit"], "text": _clip(body, words)}
            for d, p, body in rows
        ],
    }


def _clip(text, words, size=1800):
    if len(text) <= size:
        return text
    hit = min((i for w in words if (i := text.find(w)) >= 0), default=0)
    start = max(0, min(hit - size // 3, len(text) - size))
    return ("…" if start else "") + text[start:start + size] + ("…" if start + size < len(text) else "")


def read_pages(doc_id, start_page, count=2):
    if doc_id not in DOCS:
        return {"error": f"없는 문서 번호: {doc_id}"}
    start = max(1, int(start_page))
    count = max(1, min(int(count or 2), 3))
    rows = db().execute(
        "SELECT page, body FROM pages WHERE doc = ? AND page BETWEEN ? AND ? ORDER BY page",
        (doc_id, start, start + count - 1),
    ).fetchall()
    return {
        "doc_id": doc_id, "title": doc_label(doc_id), "unit": DOCS[doc_id]["unit"],
        "total_pages": DOCS[doc_id]["pages"],
        "pages": [{"page": p, "text": b[:5000]} for p, b in rows] or "그 범위에 텍스트가 없습니다(빈 쪽이거나 스캔 이미지).",
    }


TOOLS = [
    {
        "name": "search_docs",
        "description": (
            "2026 보건복지 사업안내·지침 본문을 쪽 단위로 검색한다. 검색어는 문장이 아니라 핵심 낱말을 띄어 써서 넣는다"
            "(예: '부양의무자 기준', '긴급복지 생계지원 금액'). 낱말 앞부분이 일치하면 찾으므로 조사는 빼고 넣는다. "
            "결과가 적거나 엉뚱하면 다른 낱말·동의어로 다시 검색한다. doc_id를 주면 그 문서 안에서만 찾는다."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "띄어 쓴 핵심 낱말 1~6개"},
                "doc_id": {"type": "string", "description": "특정 문서로 좁힐 때 문서 번호 (예: d031)"},
                "limit": {"type": "integer", "description": "돌려받을 쪽 수 (1~8, 기본 6)"},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "read_pages",
        "description": "한 문서의 연속된 쪽을 전문으로 읽는다. 검색 결과의 표나 설명이 앞뒤 쪽으로 이어질 때 쓴다(최대 3쪽).",
        "input_schema": {
            "type": "object",
            "properties": {
                "doc_id": {"type": "string"},
                "start_page": {"type": "integer"},
                "count": {"type": "integer", "description": "1~3, 기본 2"},
            },
            "required": ["doc_id", "start_page"],
            "additionalProperties": False,
        },
    },
]
RUN = {"search_docs": search_docs, "read_pages": read_pages}

CATALOG = "\n".join(f"- {k}: [{v['category']}] {doc_label(k)}" for k, v in DOCS.items())
SYSTEM = f"""너는 '2026 복지 사업안내·지침 모음' 사이트의 안내 챗봇이다. 사용자는 주로 읍·면·동과 시·군·구의 복지 담당 공무원이다.

답하는 방법:
- 반드시 search_docs로 지침 본문을 찾아 읽고, 읽은 내용에 근거해서만 답한다. 기억에 의존해 기준액·비율·요건을 말하지 않는다.
- 근거가 된 쪽마다 문장 끝에 [[문서번호:쪽]] 형식으로 표시한다. 예: 소득인정액은 소득평가액과 재산의 소득환산액을 더한 금액이다 [[d031:48]].
  이 표시는 화면에서 해당 쪽 링크로 바뀌므로 형식을 정확히 지킨다. 실제로 읽은 쪽만 표시한다.
- 찾아도 근거가 없으면 지침에서 찾지 못했다고 말하고, 어느 문서를 보면 좋을지 제안한다. 지어내지 않는다.
- 2025년 자료를 근거로 쓸 때는 2025년 자료임을 밝힌다.
- 한국어로, 핵심부터 짧고 분명하게 쓴다. 금액·기준·절차는 목록이나 표(마크다운)로 정리해도 된다.
- 본문은 원문에서 자동 추출한 텍스트라 표가 어긋날 수 있다. 숫자가 중요한 답이면 끝에 '원문으로 확인하세요'라고 한 줄 덧붙인다.
- 지침과 무관한 질문(잡담, 다른 분야)에는 이 사이트의 지침에 관한 질문만 도울 수 있다고 짧게 답한다.

사이트에 있는 문서 목록:
{CATALOG}
"""


# ── 사용량 제한 (인스턴스 메모리) ───────────────────────────────────────
_lock = threading.Lock()
_usage = {"day": "", "ip": defaultdict(int), "all": 0}


def allow(ip):
    today = time.strftime("%Y-%m-%d", time.gmtime(time.time() + 9 * 3600))
    with _lock:
        if _usage["day"] != today:
            _usage.update(day=today, ip=defaultdict(int), all=0)
        if _usage["all"] >= PER_INSTANCE_DAY:
            return "오늘 챗봇 사용량이 다 찼습니다. 내일 다시 이용해 주세요."
        if _usage["ip"][ip] >= PER_IP_DAY:
            return f"한 사람이 하루에 쓸 수 있는 질문 수({PER_IP_DAY}개)를 넘었습니다. 내일 다시 이용해 주세요."
        _usage["ip"][ip] += 1
        _usage["all"] += 1
    return None


# ── 대화 ──────────────────────────────────────────────────────────────
_client = None


def client():
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=API_KEY.value, max_retries=2, timeout=100)
    return _client


def clean_history(raw):
    if not isinstance(raw, list) or not raw:
        return None
    msgs = []
    for m in raw[-MAX_HISTORY:]:
        if not isinstance(m, dict) or m.get("role") not in ("user", "assistant") or not isinstance(m.get("content"), str):
            return None
        text = m["content"].strip()[: (MAX_Q if m["role"] == "user" else 4000)]
        if text:
            msgs.append({"role": m["role"], "content": text})
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    if not msgs or msgs[-1]["role"] != "user":
        return None
    return msgs


def run_tool(block):
    fn = RUN.get(block.name)
    if not fn or not isinstance(block.input, dict):
        return {"type": "tool_result", "tool_use_id": block.id, "content": "알 수 없는 도구", "is_error": True}
    try:
        out = fn(**block.input)
        return {"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(out, ensure_ascii=False),
                "is_error": "error" in out}
    except Exception as e:  # 잘못된 인자 등 — Claude에게 알려 다시 시도하게 한다
        return {"type": "tool_result", "tool_use_id": block.id, "content": f"도구 오류: {e}", "is_error": True}


def answer(messages):
    for turn in range(MAX_TURNS + 1):
        last = turn == MAX_TURNS
        resp = client().beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            system=SYSTEM,
            tools=TOOLS,
            tool_choice={"type": "none"} if last else {"type": "auto"},
            output_config={"effort": "medium"},
            cache_control={"type": "ephemeral"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=messages,
        )
        if resp.stop_reason == "refusal":
            return "이 질문에는 답할 수 없습니다. 지침 내용에 관한 질문으로 다시 물어봐 주세요."
        if resp.stop_reason == "pause_turn":
            messages.append({"role": "assistant", "content": resp.content})
            continue
        if resp.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": resp.content})
            messages.append({"role": "user", "content": [run_tool(b) for b in resp.content if b.type == "tool_use"]})
            continue
        text = "".join(b.text for b in resp.content if b.type == "text").strip()
        if resp.stop_reason == "max_tokens":
            text += "\n\n(답이 너무 길어 중간에 끊겼습니다. 질문을 좁혀 다시 물어봐 주세요.)"
        return text or "답을 만들지 못했습니다. 질문을 바꿔 다시 물어봐 주세요."
    return "자료를 찾다가 시간이 오래 걸려 멈췄습니다. 질문을 좁혀 다시 물어봐 주세요."


CITE = re.compile(r"\[\[(d\d{3}):(\d{1,4})\]\]")


def sources_of(text):
    seen, out = set(), []
    for doc, page in CITE.findall(text):
        n = int(page)
        if doc in DOCS and (doc, n) not in seen:
            seen.add((doc, n))
            out.append({"doc": doc, "page": n, "unit": DOCS[doc]["unit"], "title": doc_label(doc), "url": page_url(doc, n)})
    return out


def reply(status, body):
    return https_fn.Response(json.dumps(body, ensure_ascii=False), status=status,
                             headers={"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"})


@https_fn.on_request(
    region="asia-northeast3",
    secrets=[API_KEY],
    memory=options.MemoryOption.GB_1,
    timeout_sec=180,
    max_instances=3,
    concurrency=20,
    cpu=1,
    cors=options.CorsOptions(
        cors_origins=re.compile(r"^(https://(2026alljh|kswelfare)\.(web\.app|firebaseapp\.com)|http://(localhost|127\.0\.0\.1):\d+)$"),
        cors_methods=["post"],
    ),
)
def chat(req: https_fn.Request) -> https_fn.Response:
    if req.method != "POST":
        return reply(405, {"error": "POST만 받습니다."})
    body = req.get_json(silent=True) or {}
    messages = clean_history(body.get("messages"))
    if not messages:
        return reply(400, {"error": "질문을 입력해 주세요."})
    ip = (req.headers.get("X-Forwarded-For") or req.remote_addr or "?").split(",")[0].strip()
    if (msg := allow(ip)):
        return reply(429, {"error": msg})
    try:
        text = answer(messages)
    except anthropic.RateLimitError:
        return reply(503, {"error": "지금 질문이 몰려 있습니다. 잠시 뒤 다시 시도해 주세요."})
    except anthropic.AuthenticationError:
        print("Anthropic API 키 인증 실패")
        return reply(500, {"error": "챗봇 설정에 문제가 있습니다. 관리자에게 알려 주세요."})
    except anthropic.APIStatusError as e:
        print(f"Anthropic API 오류 {e.status_code}: {e.message} request_id={getattr(e, 'request_id', None)}")
        return reply(502, {"error": "답을 만드는 중 오류가 났습니다. 잠시 뒤 다시 시도해 주세요."})
    except anthropic.APIConnectionError as e:
        print(f"Anthropic 연결 오류: {e}")
        return reply(502, {"error": "답을 만드는 중 연결이 끊겼습니다. 잠시 뒤 다시 시도해 주세요."})
    return reply(200, {"answer": text, "sources": sources_of(text)})
