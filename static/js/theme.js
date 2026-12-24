/* Color mode toggler, after Bootstrap's docs (https://getbootstrap.com/).
   Light, dark, or auto. Auto follows the system preference. */
(() => {
  "use strict";

  const storageKey = "theme";

  const getStoredTheme = () => {
    try {
      return localStorage.getItem(storageKey);
    } catch {
      return null;
    }
  };

  const setStoredTheme = (theme) => {
    try {
      localStorage.setItem(storageKey, theme);
    } catch {
      /* Private mode can block storage. The choice still applies for this page. */
    }
  };

  const getPreferredTheme = () => {
    const storedTheme = getStoredTheme();
    if (storedTheme === "light" || storedTheme === "dark" || storedTheme === "auto") {
      return storedTheme;
    }
    return "auto";
  };

  const resolveTheme = (theme) => {
    if (theme === "auto") {
      return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    }
    return theme;
  };

  const setIcons = (resolved) => {
    const lightMark = resolved === "dark";
    document.querySelectorAll('link[rel="icon"], link[rel="apple-touch-icon"]').forEach((link) => {
      const href = link.getAttribute("href") || "";
      const isLightMark = href.includes("-light");
      link.media = isLightMark === lightMark ? "all" : "not all";
    });
  };

  const setTheme = (theme) => {
    const resolved = resolveTheme(theme);
    if (document.documentElement.getAttribute("data-bs-theme") !== resolved) {
      document.documentElement.setAttribute("data-bs-theme", resolved);
    }
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", resolved === "dark" ? "#212529" : "#ffffff");
    setIcons(resolved);
  };

  setTheme(getPreferredTheme());

  const showActiveTheme = (theme, focus = false) => {
    const themeSwitcher = document.querySelector("#theme-switcher");
    if (!themeSwitcher) return;

    const active = document.querySelector(`[data-bs-theme-value="${theme}"]`);
    if (!active) return;

    document.querySelectorAll("[data-bs-theme-value]").forEach((element) => {
      element.classList.remove("active");
      element.setAttribute("aria-pressed", "false");
      element.querySelector(".theme-check")?.classList.add("d-none");
    });

    active.classList.add("active");
    active.setAttribute("aria-pressed", "true");
    active.querySelector(".theme-check")?.classList.remove("d-none");

    const icon = themeSwitcher.querySelector(".theme-icon-active");
    const activeIcon = active.querySelector("[data-theme-icon]");
    if (icon && activeIcon) icon.innerHTML = activeIcon.innerHTML;

    const label = active.dataset.bsThemeLabel || theme;
    themeSwitcher.setAttribute("aria-label", `Theme (${label})`);

    if (focus) themeSwitcher.focus();
  };

  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    const storedTheme = getStoredTheme();
    if (storedTheme !== "light" && storedTheme !== "dark") {
      setTheme(getPreferredTheme());
    }
  });

  window.addEventListener("DOMContentLoaded", () => {
    showActiveTheme(getPreferredTheme());
    document.querySelectorAll("[data-bs-theme-value]").forEach((toggle) => {
      toggle.addEventListener("click", () => {
        const theme = toggle.getAttribute("data-bs-theme-value");
        setStoredTheme(theme);
        requestAnimationFrame(() => {
          setTheme(theme);
          showActiveTheme(theme, true);
        });
      });
    });
  });
})();
