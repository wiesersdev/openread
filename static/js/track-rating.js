const form = document.querySelector(".track-stars");
if (form) {
  const hidden = form.querySelector('input[name="score"]');
  const stars = [...form.querySelectorAll(".track-star")];
  const saved = Number(form.dataset.rating || 0);

  function paint(score) {
    stars.forEach((star, index) => {
      const fill = Math.max(0, Math.min(1, score - index)) * 100;
      const face = star.querySelector(".track-star-fill");
      if (face) face.style.width = `${fill}%`;
    });
  }

  function scoreAt(event) {
    const box = form.getBoundingClientRect();
    const ratio = Math.min(0.999, Math.max(0, (event.clientX - box.left) / box.width));
    return Math.max(0.25, Math.ceil(ratio * 20) * 0.25);
  }

  function hotStar(event) {
    const current = event.target.closest(".track-star");
    stars.forEach((star) => star.classList.toggle("is-hot", star === current));
  }

  form.addEventListener("pointerdown", (event) => {
    form.classList.add("is-preview");
    hotStar(event);
  });

  form.addEventListener("pointermove", (event) => {
    form.classList.add("is-preview");
    hotStar(event);
    paint(scoreAt(event));
  });

  form.addEventListener("pointerleave", () => {
    form.classList.remove("is-preview");
    stars.forEach((star) => star.classList.remove("is-hot"));
    paint(saved);
  });

  form.addEventListener("click", (event) => {
    if (event.detail === 0) return;
    event.preventDefault();
    if (!hidden) return;
    hidden.disabled = false;
    hidden.value = scoreAt(event).toFixed(2);
    form.querySelectorAll('button[name="score"]').forEach((button) => {
      button.disabled = true;
    });
    form.submit();
  });
}
