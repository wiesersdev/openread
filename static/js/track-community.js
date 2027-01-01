(() => {
  function form() {
    return document.getElementById("note-form");
  }

  function sync() {
    const host = form();
    if (!host) return;
    const action = host.querySelector("[name=action]");
    const target = host.querySelector("[data-suggest-target]");
    const item = host.querySelector("[data-suggest-item]");
    const value = action && action.value;
    if (target) target.hidden = value !== "replace" && value !== "remove";
    if (item) item.hidden = value !== "add" && value !== "replace";
  }

  document.addEventListener("change", (event) => {
    const host = form();
    if (!host || !host.contains(event.target)) return;
    if (event.target && event.target.name === "action") sync();
  });

  document.addEventListener("click", (event) => {
    const button = event.target.closest(".pick-proposal");
    const host = form();
    if (!button || !host) return;
    const token = host.querySelector("[name=item]");
    const chosen = document.getElementById("note-chosen");
    if (!token) return;
    token.value = button.dataset.token;
    if (chosen) chosen.textContent = button.dataset.title;
  });

  document.body.addEventListener("htmx:afterSwap", sync);
  document.body.addEventListener("htmx:oobAfterSwap", sync);
  sync();
})();
