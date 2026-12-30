// On every page: the light or dark theme, before the page is drawn, and the language list.
(() => {
  const root = document.documentElement, system = matchMedia("(prefers-color-scheme: dark)");
  let chosen = null;
  try { chosen = localStorage.getItem("theme"); } catch {}  // blocked storage: the system decides
  const show = () => {
    root.dataset.theme = chosen || (system.matches ? "dark" : "light");
    document.getElementById("mode")?.setAttribute("aria-pressed", root.dataset.theme === "dark");
  };
  show();
  system.addEventListener("change", show);

  addEventListener("DOMContentLoaded", () => {
    show();
    document.getElementById("mode").addEventListener("click", () => {
      chosen = root.dataset.theme === "dark" ? "light" : "dark";
      try { localStorage.setItem("theme", chosen); } catch {}
      if (document.startViewTransition && !matchMedia("(prefers-reduced-motion: reduce)").matches) document.startViewTransition(show); else show();
    });

    const lang = document.getElementById("lang");
    const close = () => { lang.open = false; };
    addEventListener("click", (e) => { if (!lang.contains(e.target)) close(); });
    addEventListener("blur", close);  // a click into the panel's frame
    lang.addEventListener("focusout", (e) => { if (e.relatedTarget && !lang.contains(e.relatedTarget)) close(); });
    lang.addEventListener("keydown", (e) => { if (e.key === "Escape" && lang.open) { close(); lang.querySelector("summary").focus(); } });
    lang.querySelector("ul").addEventListener("click", (e) => { const a = e.target.closest("a"); if (a) a.hash = location.hash; });  // stay in the same section
  });
})();
