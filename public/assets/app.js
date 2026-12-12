(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];

  /* 글자 크기 */
  const FS = [16, 18, 20, 22, 24];
  let fs = +localStorage.getItem("fs") || 18;
  const applyFs = () => document.documentElement.style.setProperty("--fs", fs + "px");
  applyFs();
  $$("[data-fs]").forEach(b => b.addEventListener("click", () => {
    const i = FS.indexOf(fs) + (+b.dataset.fs);
    fs = FS[Math.max(0, Math.min(FS.length - 1, i))] || 18;
    localStorage.setItem("fs", fs); applyFs();
  }));

  /* 맨 위로, 알림 */
  const top = $(".totop");
  if (top) {
    addEventListener("scroll", () => { top.style.display = scrollY > 600 ? "block" : "none"; }, { passive: true });
    top.addEventListener("click", () => scrollTo({ top: 0 }));
  }
  const toast = msg => {
    const t = $(".toast"); if (!t) return;
    t.textContent = msg; t.style.display = "block";
    clearTimeout(t._h); t._h = setTimeout(() => (t.style.display = "none"), 1600);
  };

  /* 링크 복사 */
  document.addEventListener("click", e => {
    const b = e.target.closest("[data-copy]");
    if (!b) return;
    const url = location.origin + location.pathname + "#" + b.dataset.copy;
    navigator.clipboard?.writeText(url).then(() => toast("링크를 복사했습니다"), () => prompt("링크", url));
  });

  /* Pagefind */
  let pf;
  const pagefind = async () => {
    if (!pf) {
      pf = await import(SU("/pagefind/pagefind.js"));
      await pf.options({ excerptLength: 26, ...(window.PF_BASE ? { baseUrl: window.PF_BASE } : {}) });
    }
    return pf;
  };
  const esc = s => s.replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const subLabel = u => { const m = u.match(/#p-(\d+)/); return m ? m[1] + (document.body.dataset.unit || "쪽") : "본문"; };

  async function runSearch(q, box, opts = {}, pageSize = 10) {
    box.innerHTML = '<p class="empty">본문을 찾는 중…</p>';
    const p = await pagefind();
    const r = await p.search(q, opts);
    if (!r || !r.results.length) { box.innerHTML = `<p class="empty">본문에서 “${esc(q)}”을(를) 찾지 못했습니다. 띄어쓰기를 바꾸거나 더 짧은 낱말로 찾아보세요.</p>`; return; }
    let shown = 0;
    box.innerHTML = `<p class="empty">본문 검색 결과 ${r.results.length}건</p><div class="results"></div>`;
    const list = $(".results", box);
    const more = document.createElement("button");
    more.className = "btn more"; more.textContent = "결과 더 보기";
    const render = async () => {
      const slice = await Promise.all(r.results.slice(shown, shown + pageSize).map(x => x.data()));
      shown += slice.length;
      for (const d of slice) {
        const subs = (d.sub_results || []).filter(s => s.url.includes("#p-")).slice(0, 4);
        const el = document.createElement("div");
        el.className = "res";
        el.innerHTML = `<a class="t" href="${d.url}">${esc(d.meta.title || d.url)}</a>` +
          (subs.length
            ? `<ul class="sub">${subs.map(s => `<li><a href="${s.url}">${subLabel(s.url)}</a>${s.excerpt}</li>`).join("")}</ul>`
            : `<p style="margin:.3rem 0 0;font-size:.93rem">${d.excerpt}</p>`);
        list.appendChild(el);
      }
      if (shown < r.results.length) box.appendChild(more); else more.remove();
    };
    more.onclick = render;
    await render();
  }

  /* 홈 */
  const home = $("#home");
  if (home) {
    const input = $("#q"), out = $("#found"), cards = $$(".dcard[data-title]");
    const sections = $$("[data-sec]");
    let cat = "전체", timer;
    const norm = s => s.replace(/\s+/g, "").toLowerCase();
    const filter = () => {
      let q = norm(input.value);
      if (q && !cards.some(c => norm(c.dataset.title).includes(q))) q = ""; // 제목에 없으면 목록은 그대로 둔다
      let n = 0;
      cards.forEach(c => {
        const ok = (cat === "전체" || c.dataset.cat === cat) && (!q || norm(c.dataset.title).includes(q));
        c.hidden = !ok; if (ok) n++;
      });
      sections.forEach(s => { s.hidden = !$$(".dcard", s).some(c => !c.hidden); });
      $("#count").textContent = n;
    };
    const go = () => {
      filter();
      const q = input.value.trim();
      const u = new URL(location); q ? u.searchParams.set("q", q) : u.searchParams.delete("q");
      history.replaceState(null, "", u);
      if (q.length >= 2) runSearch(q, out); else out.innerHTML = "";
    };
    input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(go, 300); });
    $("#qform").addEventListener("submit", e => { e.preventDefault(); clearTimeout(timer); go(); });
    $$(".tile").forEach(c => c.addEventListener("click", ev => {
      cat = c.dataset.cat;
      $$(".tile").forEach(x => x.setAttribute("aria-pressed", x === c));
      filter();
      // 휴대폰: 분야를 고르면 바로 아래 문서 목록으로 내려간다(주소의 ?cat= 으로 열린 경우는 제외)
      if (ev.isTrusted && matchMedia("(max-width:800px)").matches) {
        const first = sections.find(x => !x.hidden);
        if (first) scrollTo({ top: first.getBoundingClientRect().top + scrollY - ($(".top")?.offsetHeight || 0) - 10, behavior: matchMedia("(prefers-reduced-motion:reduce)").matches ? "auto" : "smooth" });
      }
    }));
    $$("[data-q]").forEach(b => b.addEventListener("click", () => { input.value = b.dataset.q; go(); }));
    const q0 = new URLSearchParams(location.search).get("q");
    if (q0) { input.value = q0; go(); }
  }

  /* 문서 */
  const doc = $("#doc");
  if (doc) {
    const { id, per, total } = doc.dataset;
    const jump = $("#jump");
    $("#jumpform")?.addEventListener("submit", e => {
      e.preventDefault();
      const n = Math.max(1, Math.min(+total, parseInt(jump.value, 10) || 1));
      const part = Math.ceil(n / +per);
      location.href = SU(`/docs/${id}/text/${part === 1 ? "" : "p" + part}#p-${n}`);
    });
    const fbox = $("#findout");
    $("#findform")?.addEventListener("submit", e => {
      e.preventDefault();
      const q = $("#find").value.trim();
      if (q) runSearch(q, fbox, { filters: { doc: id } }, 20);
    });
    const mark = () => {
      $$(".page.hit").forEach(p => p.classList.remove("hit"));
      const el = location.hash ? document.getElementById(decodeURIComponent(location.hash.slice(1))) : null;
      el?.closest(".page")?.classList.add("hit");
    };
    addEventListener("hashchange", mark); mark();
  }


  /* 문서 홈: 예전 텍스트 링크(#p-N)로 들어오면 텍스트 보기로 */
  const dh = $("#dochome");
  if (dh) {
    const m = location.hash.match(/^#p-(\d+)$/);
    if (m) {
      const n = +m[1], part = Math.ceil(n / +dh.dataset.per);
      location.replace(SU(`/docs/${dh.dataset.id}/text/${part === 1 ? "" : "p" + part}#p-${n}`));
    }
  }
  if (location.hash === "#q") addEventListener("load", () => $("#q")?.focus());

  /* 지침 챗봇 */
  const cs = document.createElement("script");
  cs.src = SU("/assets/chat.js"); cs.defer = true; document.body.append(cs);
})();
