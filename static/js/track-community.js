const form = document.getElementById("note-form");
if (form) {
  const action = form.querySelector("[name=action]");
  const target = form.querySelector("[data-suggest-target]");
  const item = form.querySelector("[data-suggest-item]");
  const token = form.querySelector("[name=item]");
  const chosen = document.getElementById("note-chosen");

  function sync() {
    const value = action && action.value;
    if (target) target.hidden = value !== "replace" && value !== "remove";
    if (item) item.hidden = value !== "add" && value !== "replace";
  }

  action && action.addEventListener("change", sync);
  sync();

  document.addEventListener("click", (event) => {
    const button = event.target.closest(".pick-proposal");
    if (!button || !token) return;
    token.value = button.dataset.token;
    if (chosen) chosen.textContent = button.dataset.title;
  });
}
