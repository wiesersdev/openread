const bindLogStars = (picker) => {
  if (!picker || picker.dataset.ready) return;
  picker.dataset.ready = "1";
  const input = picker.querySelector('input[type="hidden"]');
  const stars = [...picker.querySelectorAll(".track-star")];
  const saved = () => Number(picker.dataset.rating || 0);

  function paint(score) {
    stars.forEach((star, index) => {
      const fill = Math.max(0, Math.min(1, score - index)) * 100;
      const face = star.querySelector(".track-star-fill");
      if (face) face.style.width = `${fill}%`;
    });
  }

  function scoreAt(event) {
    const box = picker.getBoundingClientRect();
    const ratio = Math.min(0.999, Math.max(0, (event.clientX - box.left) / box.width));
    return Math.max(0.25, Math.ceil(ratio * 20) * 0.25);
  }

  function hotStar(event) {
    const current = event.target.closest(".track-star");
    stars.forEach((star) => star.classList.toggle("is-hot", star === current));
  }

  picker.addEventListener("pointerdown", (event) => {
    picker.classList.add("is-preview");
    hotStar(event);
  });

  picker.addEventListener("pointermove", (event) => {
    picker.classList.add("is-preview");
    hotStar(event);
    paint(scoreAt(event));
  });

  picker.addEventListener("pointerleave", () => {
    picker.classList.remove("is-preview");
    stars.forEach((star) => star.classList.remove("is-hot"));
    paint(saved());
  });

  picker.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-score]");
    if (!button || !input) return;
    const score = Number(button.dataset.score);
    input.value = score.toFixed(2);
    picker.dataset.rating = input.value;
    paint(score);
  });
};

const scanLogStars = (root) => {
  (root || document).querySelectorAll(".log-stars").forEach(bindLogStars);
};

scanLogStars();
document.body.addEventListener("htmx:afterSwap", () => scanLogStars(document));
document.body.addEventListener("htmx:oobAfterSwap", () => scanLogStars(document));
