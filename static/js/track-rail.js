// Horizontal cover rail: shift buttons, keyboard, and the up-next stop in view.

const bindTrackRail = () => {
  const rail = document.getElementById("track-path");
  if (!rail || rail.dataset.ready) return;
  rail.dataset.ready = "1";
  const section = rail.closest(".track-rail");
  const buttons = [...(section?.querySelectorAll(".track-rail-shift") || [])];

  const maxScroll = () => Math.max(0, rail.scrollWidth - rail.clientWidth);

  const sync = () => {
    const overflow = maxScroll() > 8;
    const left = rail.scrollLeft;
    buttons.forEach((button) => {
      const dir = Number(button.getAttribute("data-shift"));
      button.hidden = !overflow;
      button.disabled = dir < 0 ? left <= 8 : left >= maxScroll() - 8;
    });
  };

  const shift = (dir) => {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    rail.scrollBy({ left: dir * Math.round(rail.clientWidth * 0.82), behavior: reduce ? "auto" : "smooth" });
  };

  buttons.forEach((button) => {
    button.addEventListener("click", () => shift(Number(button.getAttribute("data-shift"))));
  });

  rail.addEventListener("keydown", (event) => {
    if (event.key === "ArrowRight") {
      event.preventDefault();
      shift(1);
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      shift(-1);
    }
  });

  rail.addEventListener("scroll", sync, { passive: true });
  if ("ResizeObserver" in window) new ResizeObserver(sync).observe(rail);
  else window.addEventListener("resize", sync);

  const next = rail.querySelector(".track-stop.is-next");
  if (next) next.scrollIntoView({ inline: "start", block: "nearest" });
  sync();
};

bindTrackRail();
document.body.addEventListener("htmx:afterSwap", bindTrackRail);
document.body.addEventListener("htmx:oobAfterSwap", bindTrackRail);
