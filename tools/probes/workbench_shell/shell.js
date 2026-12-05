(function () {
  const labels = { watchlist: "看盘", factors: "因子", strategies: "策略", portfolio: "组合", data: "数据", experiments: "实验", showcase: "作品" };
  const shell = document.querySelector(".shell");
  const nav = document.querySelector(".primary-nav");
  const context = document.querySelector(".context-panel");
  const inspector = document.querySelector(".inspector-panel");
  const title = document.querySelector("#page-title");
  const mobileSelect = document.querySelector("#mobile-page");
  function setPage(page) {
    document.querySelectorAll(".nav-item").forEach((item) => item.classList.toggle("active", item.dataset.page === page));
    title.textContent = labels[page] || labels.watchlist;
    shell.dataset.activePage = page;
    if (mobileSelect) mobileSelect.value = page;
  }
  function toggle(element, shellClass) { element.classList.toggle("is-collapsed"); shell.classList.toggle(shellClass, element.classList.contains("is-collapsed")); }
  document.querySelectorAll("[data-page]").forEach((item) => item.addEventListener("click", () => setPage(item.dataset.page)));
  if (mobileSelect) mobileSelect.addEventListener("change", (event) => setPage(event.target.value));
  document.querySelectorAll("[data-action='toggle-nav']").forEach((item) => item.addEventListener("click", () => toggle(nav, "nav-collapsed")));
  document.querySelectorAll("[data-action='toggle-context']").forEach((item) => item.addEventListener("click", () => toggle(context, "context-collapsed")));
  document.querySelectorAll("[data-action='toggle-inspector']").forEach((item) => item.addEventListener("click", () => toggle(inspector, "inspector-collapsed")));
  document.querySelector("[data-action='run-demo']")?.addEventListener("click", (event) => {
    event.currentTarget.textContent = "演示已排队";
    event.currentTarget.dataset.state = "pending";
  });
  setPage("watchlist");
})();
