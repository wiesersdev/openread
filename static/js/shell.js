(() => {
  const field = () => document.getElementById("q");
  const form = () => document.getElementById("site-search");
  const tagsField = () => document.getElementById("search-tags");
  const menu = () => document.getElementById("search-topics");
  const topBar = () => document.querySelector(".site-top");
  const searchOpen = () => document.querySelector(".site-search-open");
  const mobileNav = () => window.matchMedia("(width < 768px)").matches;
  const searchExpanded = () => topBar()?.classList.contains("is-searching");
  const searchCollapsed = () => {
    const search = form();
    return Boolean(search && getComputedStyle(search).display === "none");
  };
  const collapsedSearch = () => mobileNav() || searchCollapsed();
  const placeholderFor = (tags) =>
    tags ? `Search in ${tags.split(",").filter(Boolean).join(", ")}` : "A subject, a book, a movie or an author";
  const isApple = () => {
    const platform = navigator.userAgentData?.platform || navigator.platform || "";
    const ua = navigator.userAgent || "";
    return /mac|iphone|ipad|ipod|ios/i.test(platform) || /Mac|iPhone|iPad|iPod/i.test(ua);
  };
  const searchShortcut = () => (isApple() ? "⌘K" : "Ctrl K");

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
    const expanded = Boolean(open && (collapsedSearch() || searchExpanded()));
    header.classList.toggle("is-searching", expanded);
    searchOpen()?.setAttribute("aria-expanded", expanded ? "true" : "false");
    if (expanded) {
      const search = field();
      search?.focus();
      window.requestAnimationFrame(() => search?.focus());
      return;
    }
    setMenu(false);
    if (collapsedSearch() || mobileNav()) field()?.blur();
  };

  const openSearch = () => {
    if (collapsedSearch()) setMobileSearch(true);
    else field()?.focus();
  };

  const menuOpen = () => Boolean(menu() && !menu().hidden);

  const toggleSearch = () => {
    if (collapsedSearch()) {
      setMobileSearch(!searchExpanded());
      return;
    }
    if (menuOpen()) {
      setMenu(false);
      field()?.blur();
      return;
    }
    field()?.focus();
    setMenu(true);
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
    if (!(event.metaKey || event.ctrlKey) || event.altKey || event.shiftKey) return;
    if (event.key.toLowerCase() !== "k" && event.code !== "KeyK") return;
    if (!field()) return;
    event.preventDefault();
    toggleSearch();
  }, true);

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
        openSearch();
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
    if (!collapsedSearch()) setMobileSearch(false);
  });

  const keyHint = document.querySelector(".site-search-key");
  if (keyHint) {
    const shortcut = searchShortcut();
    const keys = isApple() ? "Meta+K" : "Control+K";
    keyHint.textContent = shortcut;
    keyHint.title = `Press ${shortcut} to search`;
    keyHint.hidden = false;
    field()?.setAttribute("aria-keyshortcuts", keys);
    searchOpen()?.setAttribute("aria-keyshortcuts", keys);
    searchOpen()?.setAttribute("title", `Search (${shortcut})`);
  }

  markSearch();
  const params = new URLSearchParams(window.location.search);
  if (params.get("tags") || params.get("tag") || params.get("q")) {
    openSearch();
    if (!field()?.value.trim()) setMenu(true);
  }
})();
