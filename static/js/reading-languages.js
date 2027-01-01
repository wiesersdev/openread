const bindReadingLanguages = (root) => {
  if (!root || root.dataset.ready) return;
  root.dataset.ready = "1";
  const hidden = root.querySelector("input[type=hidden]");
  const select = root.querySelector("select");
  const emptyCopy = "None chosen, so your browser's languages are used.";
  const sync = () => {
    const items = [...root.querySelectorAll("[data-code]")];
    hidden.value = items.map((item) => item.dataset.code).join(",");
    items.forEach((item, index) => {
      const up = item.querySelector("[data-up]");
      if (up) up.disabled = index === 0;
    });
  };
  const list = () => {
    let items = root.querySelector("ol");
    if (!items) {
      root.querySelector("p")?.remove();
      items = document.createElement("ol");
      items.className = "list-group list-group-numbered mb-2";
      root.insertBefore(items, select);
    }
    return items;
  };
  const showEmpty = () => {
    if (root.querySelector("[data-code]")) return;
    root.querySelector("ol")?.remove();
    if (root.querySelector("p")) return;
    const empty = document.createElement("p");
    empty.className = "small fg-3 mb-2";
    empty.textContent = emptyCopy;
    root.insertBefore(empty, select);
  };
  select.addEventListener("change", () => {
    const code = select.value;
    if (!code) return;
    const option = select.selectedOptions[0];
    const item = document.createElement("li");
    item.className = "list-group-item d-flex align-items-center gap-2";
    item.dataset.code = code;
    item.innerHTML =
      '<span class="me-auto"></span><button class="btn-text btn-sm" type="button" data-up>Up</button><button class="btn-text btn-sm" type="button" data-remove>Remove</button>';
    item.querySelector("span").textContent = option.textContent;
    list().appendChild(item);
    option.remove();
    select.value = "";
    sync();
  });
  root.addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (!button || !root.contains(button)) return;
    const item = button.closest("[data-code]");
    if (!item) return;
    if (button.hasAttribute("data-up")) {
      const previous = item.previousElementSibling;
      if (previous) item.parentNode.insertBefore(item, previous);
    }
    if (button.hasAttribute("data-remove")) {
      const option = document.createElement("option");
      option.value = item.dataset.code;
      option.textContent = item.querySelector("span").textContent;
      const options = [...select.options].slice(1);
      const spot = options.find((choice) => choice.textContent.localeCompare(option.textContent) > 0);
      select.insertBefore(option, spot || null);
      item.remove();
      showEmpty();
    }
    sync();
  });
  sync();
};

const scanReadingLanguages = (root) => {
  (root || document).querySelectorAll("[data-reading-languages]").forEach(bindReadingLanguages);
};

scanReadingLanguages();
document.body.addEventListener("htmx:afterSwap", () => scanReadingLanguages(document));
document.body.addEventListener("htmx:oobAfterSwap", () => scanReadingLanguages(document));
