(() => {
  const field = () => document.getElementById("q");
  const form = () => document.getElementById("site-search");
  const tagsField = () => document.getElementById("search-tags");
  const menu = () => document.getElementById("search-topics");
  const topBar = () => document.querySelector(".site-top");
  const searchOpen = () => document.querySelector(".site-search-open");
  const mobileNav = () => window.matchMedia("(width < 768px)").matches;
  const searchExpanded = () => topBar()?.classList.contains("is-searching");
  const placeholderFor = (tags) =>
    tags ? `Search in ${tags.split(",").filter(Boolean).join(", ")}` : "A subject, a book or an author";

  const setMenu = (open) => {
    const panel = menu();
    const search = field();
    if (!panel || !search) return;
    panel.hidden = !open;
    search.setAttribute("aria-expanded", open ? "true" : "false");
  };

  const markSearch = () => {
    const search = field();
    if (!search) return;
    search.closest(".site-search")?.classList.toggle("is-filled", search.value !== "");
  };

  const setMobileSearch = (open) => {
    const header = topBar();
    if (!header) return;
    const expanded = Boolean(open && mobileNav());
    header.classList.toggle("is-searching", expanded);
    searchOpen()?.setAttribute("aria-expanded", expanded ? "true" : "false");
    if (expanded) {
      field()?.focus();
      return;
    }
    setMenu(false);
    if (mobileNav()) field()?.blur();
  };

  const withQuery = (href, query) => {
    const url = new URL(href, window.location.origin);
    if (query) url.searchParams.set("q", query);
    else url.searchParams.delete("q");
    return url.pathname + url.search;
  };

  const syncLinks = () => {
    const search = field();
    const query = search?.value.trim() || "";
    document.querySelectorAll(".site-search-topic, .site-search-pill").forEach((link) => {
      const href = link.getAttribute("href");
      if (href) link.setAttribute("href", withQuery(href, query));
    });
  };

  const syncTags = () => {
    const host = form();
    const search = field();
    if (!host) return;
    const params = new URLSearchParams(window.location.search);
    const tags = params.get("tags") || params.get("tag") || "";
    let hidden = tagsField();
    if (!tags) {
      hidden?.remove();
    } else {
      if (!hidden) {
        hidden = document.createElement("input");
        hidden.type = "hidden";
        hidden.name = "tags";
        hidden.id = "search-tags";
        document.getElementById("search-scope")?.prepend(hidden);
      }
      hidden.value = tags;
    }
    if (search) search.placeholder = placeholderFor(tags);
    markSearch();
    syncLinks();
  };

  const syncFromUrl = () => {
    const search = field();
    if (search) search.value = new URLSearchParams(window.location.search).get("q") || "";
    syncTags();
  };

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      const panel = menu();
      if (panel && !panel.hidden) {
        setMenu(false);
        return;
      }
    }
    if (event.key === "Escape" && searchExpanded() && !field()?.value) {
      setMobileSearch(false);
      return;
    }
    if (event.key !== "/" || event.metaKey || event.ctrlKey || event.altKey) return;
    const target = event.target;
    if (target && target.closest && target.closest("input, textarea, select, [contenteditable]")) return;
    const search = field();
    if (!search) return;
    event.preventDefault();
    if (mobileNav()) setMobileSearch(true);
    else search.focus();
  });

  document.addEventListener("mousedown", (event) => {
    if (!(event.target instanceof Element)) return;
    if (!event.target.closest("#search-topics, #search-scope")) return;
    if (event.target.closest("input, textarea")) return;
    event.preventDefault();
  });

  document.addEventListener("focusin", (event) => {
    if (event.target === field()) setMenu(true);
  });

  document.addEventListener("input", (event) => {
    if (event.target !== field()) return;
    markSearch();
    syncLinks();
    if (field().value.trim()) setMenu(false);
  });

  document.addEventListener("keydown", (event) => {
    if (event.target !== field()) return;
    const search = field();
    if (event.key === "Backspace" && !search.value) {
      const pills = form()?.querySelectorAll(".site-search-pill");
      const last = pills?.[pills.length - 1];
      if (last) {
        event.preventDefault();
        last.click();
      }
      return;
    }
    if (event.key !== "Escape" || !search.value) return;
    search.value = "";
    markSearch();
    syncLinks();
    search.dispatchEvent(new Event("search", { bubbles: true }));
  });

  document.addEventListener("click", (event) => {
    if (!(event.target instanceof Element)) return;
    if (event.target.closest(".site-search-open")) {
      setMobileSearch(true);
      return;
    }
    if (event.target.closest(".site-search-back")) {
      setMobileSearch(false);
      return;
    }
    if (event.target === field()) {
      setMenu(true);
      return;
    }
    if (event.target.closest("#site-search")) return;
    setMenu(false);
  });

  document.addEventListener("focusout", (event) => {
    const host = form();
    if (!host || event.target !== field()) return;
    window.setTimeout(() => {
      if (host.contains(document.activeElement)) return;
      setMenu(false);
    }, 120);
  });

  document.body.addEventListener("htmx:afterSwap", (event) => {
    const id = event.detail.target?.id;
    if (id === "discover-body" || id === "results" || id === "search-scope" || id === "search-topics") {
      syncTags();
      const search = field();
      if (id === "discover-body" || id === "search-scope" || id === "search-topics") {
        if (mobileNav()) setMobileSearch(true);
        else search?.focus();
        setMenu(true);
        return;
      }
      if (search && document.activeElement === search && !search.value.trim()) setMenu(true);
      else setMenu(false);
    }
  });
  document.body.addEventListener("htmx:historyRestore", () => {
    syncFromUrl();
    setMenu(false);
  });
  window.addEventListener("popstate", syncFromUrl);
  window.addEventListener("resize", () => {
    if (!mobileNav()) setMobileSearch(false);
  });

  markSearch();
  const params = new URLSearchParams(window.location.search);
  if (params.get("tags") || params.get("tag") || params.get("q")) {
    if (mobileNav()) setMobileSearch(true);
    else field()?.focus();
    if (!field()?.value.trim()) setMenu(true);
  }
})();
