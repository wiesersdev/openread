(() => {
  const form = document.querySelector(".track-stars");
  if (!form) return;

  const hidden = form.querySelector('input[name="score"]');
  const stars = [...form.querySelectorAll(".track-star")];
  const caption = document.getElementById("track-rating-caption");
  const summary = document.getElementById("track-rating-summary");
  let saved = Number(form.dataset.rating || 0);
  let saving = false;

  function paint(score) {
    stars.forEach((star, index) => {
      const fill = Math.max(0, Math.min(1, score - index)) * 100;
      const face = star.querySelector(".track-star-fill");
      if (face) face.style.width = `${fill}%`;
    });
  }

  function paintStars(row, fills) {
    row.querySelectorAll(".rating-star-fill, .track-star-fill").forEach((face, index) => {
      face.style.width = `${fills[index]?.fill ?? 0}%`;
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

  function showSaved(payload) {
    saved = Number(payload.score || 0);
    form.dataset.rating = payload.score || "0";
    if (hidden) hidden.value = payload.score || "";
    paint(saved);
    form.querySelectorAll('button[name="score"]').forEach((button) => {
      button.setAttribute("aria-pressed", button.value === payload.score ? "true" : "false");
    });
    if (caption) caption.textContent = payload.label ? `Your rating · ${payload.label}` : "Rate this track";
    if (summary) {
      summary.hidden = !payload.count;
      paintStars(summary, payload.stars || []);
      const text = summary.querySelector(".track-rating-summary-text");
      if (text) text.textContent = payload.summary || "";
    }
  }

  async function save(score) {
    if (saving) return;
    saving = true;
    const body = new FormData(form);
    body.set("score", score);
    try {
      const response = await fetch(form.action, {
        method: "POST",
        headers: { Accept: "application/json" },
        body,
      });
      if (!response.ok) throw new Error("rating failed");
      showSaved(await response.json());
    } catch {
      paint(saved);
    } finally {
      saving = false;
      form.classList.remove("is-preview");
      stars.forEach((star) => star.classList.remove("is-hot"));
    }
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
    if (saving) return;
    form.classList.remove("is-preview");
    stars.forEach((star) => star.classList.remove("is-hot"));
    paint(saved);
  });

  form.addEventListener("click", (event) => {
    const button = event.target.closest('button[name="score"]');
    if (!button) return;
    event.preventDefault();
    save(button.value);
  });
})();
