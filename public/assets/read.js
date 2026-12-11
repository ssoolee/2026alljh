/* 읽기 모드: 글자 크기·줄 간격·폭·단·색·쪽 표시 설정(기억), 목차 따라가기 */
(() => {
  const body = document.body, root = document.documentElement;
  const KEY = "read-v1";
  const st = Object.assign({ fs: 1.05, lh: 0, w: 1, col: 1, theme: 0, pg: 1 }, JSON.parse(localStorage.getItem(KEY) || "{}"));
  const LH = [1.85, 2.1, 1.6], W = ["640px", "760px", "960px"], THEMES = ["", "t-sepia", "t-dark"];
  const apply = () => {
    body.style.setProperty("--rfs", st.fs + "rem");
    body.style.setProperty("--rlh", LH[st.lh]);
    body.style.setProperty("--rw", W[st.w]);
    body.classList.toggle("c2", st.col === 2);
    THEMES.forEach(t => t && body.classList.remove(t));
    if (THEMES[st.theme]) body.classList.add(THEMES[st.theme]);
    body.classList.toggle("nopg", !st.pg);
    document.querySelector('[data-r="col"]')?.setAttribute("aria-pressed", st.col === 2);
    document.querySelector('[data-r="pg"]')?.setAttribute("aria-pressed", !!st.pg);
    localStorage.setItem(KEY, JSON.stringify(st));
  };
  apply();
  document.querySelectorAll("[data-r]").forEach(b => b.addEventListener("click", () => {
    const r = b.dataset.r;
    if (r === "fs") st.fs = Math.min(1.6, Math.max(0.85, +(st.fs + 0.1 * +b.dataset.v).toFixed(2)));
    if (r === "lh") st.lh = (st.lh + 1) % LH.length;
    if (r === "w") st.w = (st.w + 1) % W.length;
    if (r === "col") st.col = st.col === 2 ? 1 : 2;
    if (r === "theme") st.theme = (st.theme + 1) % THEMES.length;
    if (r === "pg") st.pg = st.pg ? 0 : 1;
    apply();
  }));

  /* 모바일 목차 열기 */
  document.querySelector(".rb-toc")?.addEventListener("click", () => body.classList.toggle("tocopen"));
  document.querySelector(".rb-set")?.addEventListener("click", () => body.classList.toggle("toolsopen"));
  document.querySelectorAll(".rtoc a").forEach(a => a.addEventListener("click", () => body.classList.remove("tocopen")));

  /* 목차 따라가기: 화면 위쪽에 걸린 제목의 목차 항목을 강조 */
  const links = [...document.querySelectorAll(".rtoc .tree a")].filter(a => a.pathname === location.pathname);
  const byId = new Map(links.map(a => [a.hash.slice(1), a]));
  const targets = [...byId.keys()].map(id => document.getElementById(id)).filter(Boolean);
  let cur;
  const spy = () => {
    let best = targets[0];
    for (const t of targets) { if (t.getBoundingClientRect().top < 160) best = t; else break; }
    const a = best && byId.get(best.id);
    if (a && a !== cur) {
      cur?.parentElement.classList.remove("cur");
      a.parentElement.classList.add("cur");
      cur = a;
      const box = document.querySelector(".rtoc"), r = a.getBoundingClientRect(), br = box.getBoundingClientRect();
      if (r.top < br.top || r.bottom > br.bottom) box.scrollTop += r.top - br.top - br.height / 3;
    }
  };
  addEventListener("scroll", () => requestAnimationFrame(spy), { passive: true });
  spy();
})();
