import { Dialog, Menu } from "../vendor/bootstrap.bundle.min.js";

const spinner =
  '<div class="d-flex justify-content-center py-5"><span class="spinner-border" role="status"><span class="visually-hidden">Loading the book</span></span></div>';

const showDialogFailure = () => {
  const body = document.getElementById("book-dialog-body");
  const dialog = document.getElementById("book-dialog");
  if (!body || !dialog) return;
  body.innerHTML = '<p class="text-center fg-2 mb-0">That didn\'t load. Try again.</p>';
  Dialog.getOrCreateInstance(dialog).show();
};

const closeOpenMenus = () => {
  document.querySelectorAll('[data-bs-toggle="menu"][aria-expanded="true"]').forEach((toggle) => {
    Menu.getInstance(toggle)?.hide();
  });
};

const openBook = (link) => {
  const dialog = document.getElementById("book-dialog");
  const body = document.getElementById("book-dialog-body");
  const title = document.getElementById("book-dialog-title");
  if (!dialog || !body) return;
  // This click never bubbles, so Bootstrap would otherwise leave an open
  // theme or account menu sitting behind the dialog.
  closeOpenMenus();
  if (title) title.textContent = "Book";
  body.innerHTML = spinner;
  Dialog.getOrCreateInstance(dialog).show();
  const path = link.getAttribute("hx-get");
  if (!path || !window.htmx) {
    showDialogFailure();
    return;
  }
  // Ask from the dialog, not from the link. A link inside Discover or the shelf
  // otherwise shares that page's request slot, and the next search cancels the book.
  window.htmx.ajax("GET", path, { source: body, target: body, swap: "innerHTML" }).catch(() => {
    if (body.textContent.includes("Loading the book")) showDialogFailure();
  });
};

document.body.addEventListener(
  "click",
  (event) => {
    const source = event.target instanceof Element ? event.target : null;
    const link = source && source.closest("a[hx-get][hx-target='#book-dialog-body']");
    if (!link) return;
    event.preventDefault();
    event.stopPropagation();
    openBook(link);
  },
  true,
);

document.body.addEventListener("htmx:afterSwap", (event) => {
  if (!event.detail.target || event.detail.target.id !== "book-dialog-body") return;
  const dialog = document.getElementById("book-dialog");
  if (!dialog) return;
  const heading = event.detail.target.querySelector("h2");
  const title = document.getElementById("book-dialog-title");
  if (heading && title) title.textContent = heading.textContent;
  Dialog.getOrCreateInstance(dialog).show();
});

document.body.addEventListener("htmx:responseError", (event) => {
  if (event.detail.target && event.detail.target.id === "book-dialog-body") showDialogFailure();
});
document.body.addEventListener("htmx:sendError", (event) => {
  if (event.detail.target && event.detail.target.id === "book-dialog-body") showDialogFailure();
});
