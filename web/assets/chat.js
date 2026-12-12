/* 지침 챗봇 — Firebase Functions의 chat 함수에 묻고, 답의 [[문서:쪽]] 표시를 해당 쪽 링크로 바꾼다. */
(() => {
  const KEY = "chat-v1";
  const API = "https://asia-northeast3-ypwelfare.cloudfunctions.net/chat";
  const esc = s => s.replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  let hist = [];
  try { hist = JSON.parse(sessionStorage.getItem(KEY) || "[]"); } catch { hist = []; }
  const save = () => sessionStorage.setItem(KEY, JSON.stringify(hist.slice(-20)));

  const fab = document.createElement("button");
  fab.className = "chat-fab"; fab.type = "button";
  fab.innerHTML = "💬 <span>지침에 물어보기</span>";
  fab.setAttribute("aria-label", "지침 챗봇 열기");

  const box = document.createElement("section");
  box.className = "chat"; box.hidden = true;
  box.setAttribute("aria-label", "지침 챗봇");
  box.innerHTML = `
<header><b>지침 챗봇</b><span class="sp"></span>
<button type="button" class="chat-new" title="새 대화">새 대화</button>
<button type="button" class="chat-x" aria-label="닫기">✕</button></header>
<div class="chat-log" aria-live="polite"></div>
<form class="chat-form"><textarea rows="2" maxlength="600" placeholder="예: 긴급복지 생계지원 금액이 얼마예요?" aria-label="질문"></textarea>
<button class="btn pri" type="submit">보내기</button></form>
<p class="chat-note">AI가 지침 본문을 찾아 답합니다. 틀릴 수 있으니 링크된 쪽과 원문으로 꼭 확인하세요. 개인정보는 넣지 마세요.</p>`;
  document.body.append(fab, box);

  const log = box.querySelector(".chat-log");
  const form = box.querySelector(".chat-form");
  const ta = form.querySelector("textarea");
  const send = form.querySelector("button");

  /* 아주 작은 마크다운: 표, 목록, 굵게, 문단 + [[d001:3]] 인용 */
  const cite = (s, src) => s.replace(/\[\[(d\d{3}):(\d{1,4})\]\]/g, (_, d, p) => {
    const m = src.find(x => x.doc === d && x.page === +p);
    if (!m) return "";
    return `<a class="cite" href="${SU(m.url)}" title="${esc(m.title)} ${p}${m.unit}">${p}${esc(m.unit)}</a>`;
  });
  const inline = (s, src) => cite(esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>"), src);
  const render = (text, src = []) => {
    const out = [], lines = text.split("\n");
    for (let i = 0; i < lines.length; i++) {
      const l = lines[i];
      if (/^\s*\|.*\|\s*$/.test(l)) {
        const rows = [];
        while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) rows.push(lines[i++]);
        i--;
        const cells = r => r.trim().slice(1, -1).split("|").map(c => c.trim());
        const body = rows.filter(r => !/^\s*\|[\s:|-]+\|\s*$/.test(r));
        out.push("<div class='tw'><table>" + body.map((r, k) =>
          "<tr>" + cells(r).map(c => k === 0 ? `<th>${inline(c, src)}</th>` : `<td>${inline(c, src)}</td>`).join("") + "</tr>").join("") + "</table></div>");
      } else if (/^\s*([-*]|\d+\.)\s+/.test(l)) {
        const ol = /^\s*\d+\./.test(l), items = [];
        while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) items.push(lines[i++].replace(/^\s*([-*]|\d+\.)\s+/, ""));
        i--;
        out.push(`<${ol ? "ol" : "ul"}>` + items.map(x => `<li>${inline(x, src)}</li>`).join("") + `</${ol ? "ol" : "ul"}>`);
      } else if (/^#{1,4}\s/.test(l)) {
        out.push(`<p><b>${inline(l.replace(/^#+\s/, ""), src)}</b></p>`);
      } else if (l.trim()) {
        out.push(`<p>${inline(l, src)}</p>`);
      }
    }
    if (src.length) {
      out.push("<div class='srcs'><b>근거</b>" + src.map(s =>
        `<a href="${SU(s.url)}">${esc(s.title)} · ${s.page}${esc(s.unit)}</a>`).join("") + "</div>");
    }
    return out.join("");
  };

  const add = (role, html) => {
    const el = document.createElement("div");
    el.className = "msg " + role; el.innerHTML = html;
    log.append(el); log.scrollTop = log.scrollHeight;
    return el;
  };
  const hello = () => add("bot", "<p>2026 복지 사업안내·지침에서 찾아 답해 드립니다. 궁금한 기준·금액·절차를 물어보세요.</p>");
  const redraw = () => {
    log.innerHTML = ""; hello();
    hist.forEach(m => add(m.role === "user" ? "me" : "bot", m.role === "user" ? `<p>${esc(m.content)}</p>` : render(m.content, m.sources)));
  };

  const open = v => {
    box.hidden = !v; fab.hidden = v;
    if (v) { if (!log.children.length) redraw(); ta.focus(); }
  };
  fab.addEventListener("click", () => open(true));
  box.querySelector(".chat-x").addEventListener("click", () => open(false));
  box.querySelector(".chat-new").addEventListener("click", () => { hist = []; save(); redraw(); ta.focus(); });
  addEventListener("keydown", e => { if (e.key === "Escape" && !box.hidden) open(false); });
  ta.addEventListener("keydown", e => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); }
  });

  let busy = false;
  form.addEventListener("submit", async e => {
    e.preventDefault();
    const q = ta.value.trim();
    if (!q || busy) return;
    busy = true; send.disabled = true; ta.value = "";
    add("me", `<p>${esc(q)}</p>`);
    hist.push({ role: "user", content: q }); save();
    const wait = add("bot wait", "<p>지침을 찾아 읽는 중입니다… <small>(20~60초쯤 걸릴 수 있어요)</small></p>");
    try {
      const r = await fetch(API, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ messages: hist.map(({ role, content }) => ({ role, content })).slice(-10) }),
      });
      const j = await r.json().catch(() => ({}));
      if (!r.ok || !j.answer) throw new Error(j.error || `오류가 났습니다 (${r.status}).`);
      wait.remove();
      hist.push({ role: "assistant", content: j.answer, sources: j.sources || [] }); save();
      add("bot", render(j.answer, j.sources || []));
    } catch (err) {
      wait.remove();
      hist.pop(); save();
      add("bot err", `<p>${esc(err.message || "연결에 실패했습니다.")}</p>`);
      ta.value = q;
    } finally {
      busy = false; send.disabled = false; ta.focus();
    }
  });
})();
