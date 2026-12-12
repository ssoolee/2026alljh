/* 원문 낱장 보기: #쪽번호, ◀▶·키보드, 썸네일, 전체 PDF의 해당 쪽 열기 */
(() => {
  const v = document.getElementById("view");
  const id = v.dataset.id, N = +v.dataset.n, PER = +v.dataset.per;
  const img = document.getElementById("vimg"), num = document.getElementById("vnum");
  const thumbs = document.getElementById("vthumbs");
  const stage = document.querySelector(".vstage");
  let n = 1;

  /* 썸네일 (화면에 들어올 때 불러오기) */
  const io = new IntersectionObserver(es => es.forEach(x => {
    if (x.isIntersecting) { const im = x.target.querySelector("img"); im.src = im.dataset.src; io.unobserve(x.target); }
  }), { root: thumbs, rootMargin: "400px" });
  const frag = document.createDocumentFragment();
  for (let i = 1; i <= N; i++) {
    const a = document.createElement("a");
    a.href = "#" + i;
    a.innerHTML = `<img data-src="${SU(`/pages/${id}/t${i}.webp`)}" alt="" width="76" height="104">${i}`;
    frag.append(a); io.observe(a);
  }
  thumbs.append(frag);

  const show = k => {
    n = Math.min(N, Math.max(1, k | 0 || 1));
    img.src = SU(`/pages/${id}/${n}.webp`);
    img.alt = `원문 ${n}쪽`;
    num.value = n;
    const pdf = document.getElementById("vpdf");
    if (pdf) pdf.href = `${v.dataset.pdf}#page=${n}`;
    const part = Math.ceil(n / PER);
    document.getElementById("vtext").href = SU(`/docs/${id}/text/${part === 1 ? "" : "p" + part}#p-${n}`);
    const rd = document.getElementById("vread");
    if (rd) {
      let s = null;
      for (let p = n; p >= 1 && !s; p--) s = window.SEC_OF[p];
      rd.href = SU(`/docs/${id}/read/${s || 1}#pg-${n}`);
    }
    [...thumbs.children].forEach((a, i) => a.classList.toggle("on", i + 1 === n));
    const on = thumbs.children[n - 1];
    on && thumbs.scrollTo({ left: on.offsetLeft - thumbs.clientWidth / 2 + 38, behavior: "smooth" });
    // 다음 쪽 미리 불러오기
    if (n < N) new Image().src = SU(`/pages/${id}/${n + 1}.webp`);
    document.title = document.title.replace(/^(\d+쪽 · )?/, `${n}쪽 · `);
  };
  const go = k => { k = Math.min(N, Math.max(1, k | 0 || 1)); if (k !== n) history.replaceState(null, "", "#" + k); show(k); };
  addEventListener("hashchange", () => { const n = +location.hash.slice(1); if (n) show(n); });  // #tour 같은 글자 주소는 무시
  document.querySelectorAll("[data-go]").forEach(b => b.addEventListener("click", () => go(n + +b.dataset.go)));
  document.getElementById("vjump").addEventListener("submit", e => { e.preventDefault(); go(+num.value); });
  num.addEventListener("change", () => go(+num.value));
  addEventListener("keydown", e => {
    if (e.target.matches("input,textarea")) return;
    if (e.key === "ArrowRight" || e.key === "PageDown") { e.preventDefault(); go(n + 1); }
    if (e.key === "ArrowLeft" || e.key === "PageUp") { e.preventDefault(); go(n - 1); }
  });
  /* 화면 맞춤: 폭 ↔ 높이 */
  const FIT = "view-fit";
  if (localStorage.getItem(FIT) === "h") stage.classList.add("fith");
  document.getElementById("vfit").addEventListener("click", () => {
    stage.classList.toggle("fith");
    localStorage.setItem(FIT, stage.classList.contains("fith") ? "h" : "w");
  });
  /* 이미지 왼쪽/오른쪽 눌러 넘기기 */
  img.addEventListener("click", e => { const r = img.getBoundingClientRect(); go(n + (e.clientX - r.left < r.width / 3 ? -1 : 1)); });
  show(+location.hash.slice(1) || 1);
})();
