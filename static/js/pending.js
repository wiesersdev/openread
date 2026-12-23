// Swaps wait on the server. Paint the placeholders the moment the request
// leaves, so a tab or a shelf does not sit on the previous list.

const caps = { books: 24, tracks: 6 };

const shownCount = (node) => {
  if (!node) return null;
  const digits = node.textContent.replace(/[^\d]/g, "");
  return digits ? Number(digits) : null;
};

const paint = (id, templateId, count) => {
  const slot = document.getElementById(id);
  const template = document.getElementById(templateId);
  if (!slot || !template) return;
  const fragment = template.content.cloneNode(true);
  const cap = templateId.includes("track") ? caps.tracks : caps.books;
  const limit = count == null ? cap : Math.min(Math.max(count, 0), cap);
  fragment.querySelectorAll("[data-placeholder-item]").forEach((item, index) => {
    if (index >= limit) item.remove();
  });
  if (limit === 0) fragment.querySelectorAll("[data-placeholder-heading]").forEach((heading) => heading.remove());
  slot.replaceChildren(fragment);
  slot.setAttribute("aria-busy", "true");
};

const requestedView = (elt) => {
  const url = elt.getAttribute("hx-get") || "";
  const params = new URLSearchParams(url.split("?")[1] || "");
  if (params.get("view") === "books") return "books";
  if (params.get("view") === "tracks") return "tracks";
  const current = document.querySelector("#discover-body input[name=view]");
  return current && current.value === "books" ? "books" : "tracks";
};

const currentView = () => {
  const current = document.querySelector("#discover-body input[name=view]");
  return current && current.value === "books" ? "books" : "tracks";
};

const activateTabs = (view) => {
  document.querySelectorAll("#discover-body [role=tab]").forEach((tab) => {
    const on = requestedView(tab) === view;
    tab.classList.toggle("is-active", on);
    tab.setAttribute("aria-selected", on ? "true" : "false");
  });
};

const showDiscover = (elt) => {
  const view = requestedView(elt);
  const previous = currentView();
  const badge = document.getElementById(view === "books" ? "book-total" : "track-total");
  paint("results", view === "books" ? "placeholder-books" : "placeholder-tracks", shownCount(badge));
  if (view === previous) {
    if (view === "books" && elt.matches("#discover-filters a")) activatePill(elt);
    return;
  }
  const input = document.querySelector("#discover-body input[name=view]");
  if (input) input.value = view;
  document.querySelector("#discover-body input[name=tags]")?.remove();
  document.querySelector("#discover-body input[name=category]")?.remove();
  activateTabs(view);
  const intro = document.getElementById("discover-intro");
  const tab = [...document.querySelectorAll("#discover-body [role=tab]")].find((item) => requestedView(item) === view);
  if (intro && tab && tab.dataset.intro) intro.textContent = tab.dataset.intro;
  const search = document.getElementById("q");
  if (search && tab && tab.dataset.placeholder) search.placeholder = tab.dataset.placeholder;
  const filters = document.getElementById("discover-filters");
  if (filters) filters.hidden = true;
};

const activatePill = (link) => {
  const row = link.parentElement;
  if (!row) return;
  row.querySelectorAll(":scope > a").forEach((pill) => {
    const on = pill === link;
    pill.classList.toggle("btn-solid", on);
    pill.classList.toggle("btn-styled", on);
    pill.classList.toggle("btn-outline", !on);
    if (on) {
      pill.classList.add("theme-primary");
      pill.classList.remove("theme-secondary");
    } else {
      pill.classList.add("theme-secondary");
      pill.classList.remove("theme-primary");
    }
  });
};

const showShelf = (elt) => {
  const url = elt.getAttribute("hx-get") || "";
  const shelf = new URLSearchParams(url.split("?")[1] || "").get("shelf");
  const badge = elt.matches("a") ? elt.querySelector(".badge") : null;
  paint(
    "shelf-results",
    shelf === "tracks" ? "placeholder-shelf-tracks" : "placeholder-shelf-books",
    shownCount(badge),
  );
  if (elt.matches("a")) activatePill(elt);
};

const failed = (target) => {
  if (!target) return;
  const slot =
    target.id === "results" || target.id === "discover-body"
      ? document.getElementById("results")
      : target.id === "bookshelf-body"
        ? document.getElementById("shelf-results")
        : null;
  if (!slot) return;
  slot.removeAttribute("aria-busy");
  slot.replaceChildren();
  const note = document.createElement("p");
  note.className = "text-center fg-2 mb-0";
  note.textContent = "That didn't load. Try again.";
  slot.append(note);
};

const showPicker = (selector) => {
  const slot = document.querySelector(selector);
  if (!slot) return;
  slot.setAttribute("aria-busy", "true");
  slot.innerHTML =
    '<p class="small fg-3 mb-0"><span class="spinner-border spinner-sm me-2" aria-hidden="true"></span>Searching</p>';
};

document.body.addEventListener("htmx:beforeRequest", (event) => {
  const elt = event.detail.elt;
  if (!(elt instanceof Element)) return;
  const target = elt.getAttribute("hx-target");
  if (target === "#results" || target === "#discover-body") showDiscover(elt);
  else if (target === "#bookshelf-body") showShelf(elt);
  else if (target === "#picker" || target === "#book-picker") showPicker(target);
});

document.body.addEventListener("htmx:responseError", (event) => failed(event.detail.target));
document.body.addEventListener("htmx:sendError", (event) => failed(event.detail.target));
