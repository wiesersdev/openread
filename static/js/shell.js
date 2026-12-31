(() => {
  const field = () => document.getElementById("q");
  const form = () => document.getElementById("site-search");
  const tagsField = () => document.getElementById("search-tags");
  const menu = () => document.getElementById("search-topics");
  const topBar = () => document.querySelector(".site-top");
  const searchOpen = () => document.querySelector(".site-search-open");
  const clearButton = () => document.querySelector(".site-search-clear");
  const mobileNav = () => window.matchMedia("(width < 768px)").matches;
  const searchExpanded = () => topBar()?.classList.contains("is-searching");
  const searchCollapsed = () => {
    const search = form();
    return Boolean(search && getComputedStyle(search).display === "none");
  };
  const collapsedSearch = () => mobileNav() || searchCollapsed();
  const placeholderFor = (tags) => {
    if (tags) return mobileNav() ? "Search" : `Search in ${tags.split(",").filter(Boolean).join(", ")}`;
    return mobileNav() ? "Tracks, books, movies" : "A subject, a book, a movie or an author";
  };
  const isApple = () => {
    const platform = navigator.userAgentData?.platform || navigator.platform || "";
    const ua = navigator.userAgent || "";
    return /mac|iphone|ipad|ipod|ios/i.test(platform) || /Mac|iPhone|iPad|iPod/i.test(ua);
  };
  const searchShortcut = () => (isApple() ? "⌘K" : "Ctrl K");
  const onDiscover = () => location.pathname === "/discover/" || location.pathname === "/discover";
  let suggestTimer = 0;
  let activeHit = -1;

  const hits = () => [...(menu()?.querySelectorAll(".site-search-hit") || [])];

  const setActiveHit = (index) => {
    const items = hits();
    items.forEach((item) => item.classList.remove("is-active"));
    if (!items.length) {
      activeHit = -1;
      return;
    }
    activeHit = (index + items.length) % items.length;
    items[activeHit].classList.add("is-active");
    items[activeHit].scrollIntoView({ block: "nearest" });
  };

  const setMenu = (open) => {
    const panel = menu();
    const search = field();
    if (!panel || !search) return;
    panel.hidden = !open;
    search.setAttribute("aria-expanded", open ? "true" : "false");
    if (!open) {
      activeHit = -1;
      hits().forEach((item) => item.classList.remove("is-active"));
    }
  };

  const currentTags = () => tagsField()?.value || new URLSearchParams(window.location.search).get("tags") || "";
  const hasSearch = () => Boolean(field()?.value.trim() || currentTags());

  const markSearch = () => {
    const search = field();
    const host = form();
    if (!search || !host) return;
    const filled = Boolean(search.value || currentTags());
    host.classList.toggle("is-filled", Boolean(search.value));
    host.classList.toggle("has-query", filled);
    const clear = clearButton();
    if (clear) clear.hidden = !filled;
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
      setMenu(true);
      return;
    }
    setMenu(false);
    if (collapsedSearch() || mobileNav()) field()?.blur();
  };

  const showMobileSearch = () => {
    const header = topBar();
    if (!header || !mobileNav()) return;
    header.classList.add("is-searching");
    searchOpen()?.setAttribute("aria-expanded", "true");
  };

  const closeMobileSearch = () => {
    setMenu(false);
    field()?.blur();
    if (hasSearch()) {
      showMobileSearch();
      return;
    }
    setMobileSearch(false);
  };

  const openSearch = () => {
    if (collapsedSearch()) setMobileSearch(true);
    else {
      field()?.focus();
      setMenu(true);
    }
  };

  const withQuery = (href, query) => {
    const url = new URL(href, window.location.origin);
    if (query) url.searchParams.set("q", query);
    else url.searchParams.delete("q");
    if (!url.searchParams.get("tags")) url.searchParams.delete("tags");
    const search = url.searchParams.toString();
    return search ? `${url.pathname}?${search}` : url.pathname;
  };

  const syncLinks = () => {
    const search = field();
    const query = search?.value.trim() || "";
    document.querySelectorAll(".site-search-topic, .site-search-pill, .site-search-all").forEach((link) => {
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

  const refreshSuggestions = () => {
    window.clearTimeout(suggestTimer);
    suggestTimer = window.setTimeout(async () => {
      const params = new URLSearchParams();
      const query = field()?.value.trim() || "";
      const tags = currentTags();
      if (query) params.set("q", query);
      if (tags) params.set("tags", tags);
      if (onDiscover()) params.set("from", "discover");
      try {
        const response = await fetch(`/discover/suggest/?${params.toString()}`, {
          headers: { "HX-Request": "true", "HX-Current-URL": window.location.href },
        });
        if (!response.ok) return;
        const html = await response.text();
        const next = new DOMParser().parseFromString(html, "text/html").getElementById("search-topics");
        const panel = menu();
        if (next && panel) panel.replaceWith(next);
        syncLinks();
        if (document.activeElement === field()) setMenu(true);
      } catch {
        /* Keep the last suggestions if the request fails. */
      }
    }, 160);
  };

  const resetSearch = () => {
    const search = field();
    if (search) search.value = "";
    tagsField()?.remove();
    setMenu(false);
    field()?.blur();
    if (onDiscover() && window.htmx) {
      window.history.pushState({}, "", "/discover/");
      syncTags();
      if (mobileNav()) setMobileSearch(false);
      window.htmx.ajax("GET", "/discover/", { target: "#discover-body", swap: "outerHTML" });
      return;
    }
    window.location.assign("/discover/");
  };

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      const panel = menu();
      if (panel && !panel.hidden) {
        event.preventDefault();
        event.stopPropagation();
        setMenu(false);
        return;
      }
      if (searchExpanded()) {
        event.preventDefault();
        closeMobileSearch();
        return;
      }
      if (document.activeElement === field()) {
        field()?.blur();
      }
    }
    if (!(event.metaKey || event.ctrlKey) || event.altKey || event.shiftKey) return;
    if (event.key.toLowerCase() !== "k" && event.code !== "KeyK") return;
    if (!field()) return;
    event.preventDefault();
    openSearch();
    refreshSuggestions();
  }, true);

  document.addEventListener("mousedown", (event) => {
    if (!(event.target instanceof Element)) return;
    if (!event.target.closest("#search-topics, #search-scope, .site-search-clear")) return;
    if (event.target.closest("input, textarea")) return;
    event.preventDefault();
  });

  document.addEventListener("focusin", (event) => {
    if (event.target === field()) {
      setMenu(true);
      refreshSuggestions();
    }
  });

  document.addEventListener("input", (event) => {
    if (event.target !== field()) return;
    markSearch();
    syncLinks();
    setMenu(true);
    refreshSuggestions();
  });

  document.addEventListener("keydown", (event) => {
    if (event.target !== field()) return;
    const search = field();
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setMenu(true);
      setActiveHit(activeHit + 1);
      return;
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      setMenu(true);
      setActiveHit(activeHit - 1);
      return;
    }
    if (event.key === "Enter" && activeHit >= 0) {
      const item = hits()[activeHit];
      if (item) {
        event.preventDefault();
        item.click();
        return;
      }
    }
    if (event.key === "Backspace" && !search.value) {
      const pills = form()?.querySelectorAll(".site-search-pill");
      const last = pills?.[pills.length - 1];
      if (last) {
        event.preventDefault();
        last.click();
      }
      return;
    }
    if (event.key !== "Escape") return;
    setMenu(false);
    search.blur();
  });

  document.addEventListener("click", (event) => {
    if (!(event.target instanceof Element)) return;
    if (event.target.closest(".site-search-clear")) {
      event.preventDefault();
      resetSearch();
      return;
    }
    if (event.target.closest(".site-search-open")) {
      if (searchExpanded()) closeMobileSearch();
      else setMobileSearch(true);
      return;
    }
    if (event.target.closest(".site-search-back")) {
      closeMobileSearch();
      return;
    }
    if (event.target.closest(".site-search-topic, .site-search-pill, .site-search-hit")) {
      setMenu(false);
      if (mobileNav() && hasSearch()) showMobileSearch();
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

  document.body.addEventListener("htmx:configRequest", (event) => {
    if (event.detail.parameters?.q === "") delete event.detail.parameters.q;
  });

  document.body.addEventListener("htmx:afterSwap", (event) => {
    const id = event.detail.target?.id;
    if (id === "discover-body" || id === "results" || id === "search-scope" || id === "search-topics") {
      syncTags();
      if (mobileNav() && hasSearch()) showMobileSearch();
      const search = field();
      if (id === "results" && search && document.activeElement === search) {
        setMenu(true);
        refreshSuggestions();
        return;
      }
      if (id !== "results") setMenu(false);
      else if (!search || document.activeElement !== search) setMenu(false);
    }
  });
  document.body.addEventListener("htmx:historyRestore", () => {
    syncFromUrl();
    setMenu(false);
    if (mobileNav() && hasSearch()) showMobileSearch();
  });
  window.addEventListener("popstate", () => {
    syncFromUrl();
    setMenu(false);
    if (mobileNav() && hasSearch()) showMobileSearch();
    else if (mobileNav()) setMobileSearch(false);
  });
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

  syncTags();
  const params = new URLSearchParams(window.location.search);
  if (mobileNav() && (params.get("tags") || params.get("tag") || params.get("q"))) {
    showMobileSearch();
  }
})();
