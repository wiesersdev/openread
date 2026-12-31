/* Paint track cards and the detail shelf from the colours of their covers.
   Visible pictures load like every other cover. Colour sampling uses a CORS
   copy, so a cached cover from a book page cannot block the card. */

const clamp = (value, min, max) => Math.min(max, Math.max(min, value));

const rgbToHsl = (r, g, b) => {
  r /= 255;
  g /= 255;
  b /= 255;
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  const light = (max + min) / 2;
  if (max === min) return [0, 0, light];
  const delta = max - min;
  const sat = light > 0.5 ? delta / (2 - max - min) : delta / (max + min);
  let hue = 0;
  if (max === r) hue = (g - b) / delta + (g < b ? 6 : 0);
  else if (max === g) hue = (b - r) / delta + 2;
  else hue = (r - g) / delta + 4;
  return [hue * 60, sat, light];
};

const hslToRgb = (hue, sat, light) => {
  hue = ((hue % 360) + 360) % 360;
  const chroma = (1 - Math.abs(2 * light - 1)) * sat;
  const mid = chroma * (1 - Math.abs(((hue / 60) % 2) - 1));
  const match = light - chroma / 2;
  let r = 0;
  let g = 0;
  let b = 0;
  if (hue < 60) [r, g, b] = [chroma, mid, 0];
  else if (hue < 120) [r, g, b] = [mid, chroma, 0];
  else if (hue < 180) [r, g, b] = [0, chroma, mid];
  else if (hue < 240) [r, g, b] = [0, mid, chroma];
  else if (hue < 300) [r, g, b] = [mid, 0, chroma];
  else [r, g, b] = [chroma, 0, mid];
  return [Math.round((r + match) * 255), Math.round((g + match) * 255), Math.round((b + match) * 255)];
};

const cssRgb = ([r, g, b], alpha) => (alpha == null ? `rgb(${r} ${g} ${b})` : `rgb(${r} ${g} ${b} / ${alpha})`);

const mixRgb = (left, right, amount) =>
  left.map((channel, index) => Math.round(channel + (right[index] - channel) * amount));

const chromaOf = (rgb) => rgbToHsl(...rgb)[1];

const withHue = (rgb, donor) => {
  const [hue, sat, light] = rgbToHsl(...rgb);
  if (sat >= 0.14) return rgb;
  const [donorHue, donorSat] = rgbToHsl(...donor);
  if (donorSat < 0.14) return rgb;
  return hslToRgb(donorHue, Math.max(donorSat * 0.72, 0.38), clamp(light, 0.28, 0.55));
};

const tone = (rgb, lightShift = 0) => {
  const [hue, sat, light] = rgbToHsl(...rgb);
  if (sat < 0.1) return hslToRgb(hue, 0.1, clamp(0.34 + lightShift, 0.26, 0.44));
  const nextSat = clamp(Math.max(sat * 1.05, 0.46), 0.46, 0.84);
  const nextLight = clamp(light * 0.62 + 0.16 + lightShift, 0.3, 0.54);
  return hslToRgb(hue, nextSat, nextLight);
};

const sampleCover = (img) => {
  const canvas = document.createElement("canvas");
  const width = 36;
  const height = 54;
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx) return null;
  try {
    ctx.drawImage(img, 0, 0, width, height);
    const pixels = ctx.getImageData(0, 0, width, height).data;
    const buckets = new Map();
    let fallback = [0, 0, 0, 0];
    for (let i = 0; i < pixels.length; i += 4) {
      const r = pixels[i];
      const g = pixels[i + 1];
      const b = pixels[i + 2];
      const a = pixels[i + 3];
      if (a < 180) continue;
      fallback[0] += r;
      fallback[1] += g;
      fallback[2] += b;
      fallback[3] += 1;
      const [, sat, light] = rgbToHsl(r, g, b);
      if (light < 0.07 || light > 0.94) continue;
      if (sat < 0.12 && light > 0.52) continue;
      const key = `${r >> 4}-${g >> 4}-${b >> 4}`;
      const bucket = buckets.get(key) || { r: 0, g: 0, b: 0, n: 0, score: 0 };
      bucket.r += r;
      bucket.g += g;
      bucket.b += b;
      bucket.n += 1;
      bucket.score += 0.15 + sat * 4.2 + (1 - Math.abs(light - 0.46));
      buckets.set(key, bucket);
    }
    let best = null;
    buckets.forEach((bucket) => {
      if (!best || bucket.score > best.score) best = bucket;
    });
    if (best) return [Math.round(best.r / best.n), Math.round(best.g / best.n), Math.round(best.b / best.n)];
    if (!fallback[3]) return null;
    return [Math.round(fallback[0] / fallback[3]), Math.round(fallback[1] / fallback[3]), Math.round(fallback[2] / fallback[3])];
  } catch {
    return null;
  }
};

const spreadColours = (colours) => {
  if (colours.length <= 3) return colours;
  return [colours[0], colours[Math.floor((colours.length - 1) / 2)], colours[colours.length - 1]];
};

const corsUrl = (src) => {
  const url = new URL(src, location.href);
  url.searchParams.set("cors", "1");
  return url.href;
};

const sameOrigin = (src) => {
  try {
    return new URL(src, location.href).origin === location.origin;
  } catch {
    return false;
  }
};

const loadCorsCover = (src) =>
  new Promise((resolve) => {
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = corsUrl(src);
  });

const sampleSources = async (images) => {
  const chosen = images.filter((img) => img.naturalWidth > 0).slice(0, 3);
  const samples = await Promise.all(
    chosen.map(async (img) => {
      if (sameOrigin(img.currentSrc || img.src)) return sampleCover(img);
      const corsImg = await loadCorsCover(img.currentSrc || img.src);
      return corsImg ? sampleCover(corsImg) : null;
    }),
  );
  return samples.filter(Boolean);
};

const markCover = (img) => {
  const cover = img.closest(".track-card-cover");
  if (!cover) return;
  cover.classList.remove("is-pending");
  if (img.naturalWidth > 0) cover.classList.add("is-loaded");
  else cover.classList.add("is-missing");
};

const watchCover = (img) => {
  if (img.dataset.coverWatched === "1") {
    if (img.complete) markCover(img);
    return;
  }
  img.dataset.coverWatched = "1";
  img.addEventListener("load", () => markCover(img));
  img.addEventListener("error", () => markCover(img));
  if (img.complete) markCover(img);
};

const coverImages = (surface) => [...surface.querySelectorAll(".track-card-cover img, .book-track-cover img")];

const useFallback = (surface) => {
  const fallback = surface.dataset.fallback;
  if (!fallback || surface.dataset.mix === "1") return;
  surface.classList.add("track-backdrop", `track-backdrop-${fallback}`);
};

const paintSurface = async (surface) => {
  if (
    surface.dataset.mix === "1" ||
    surface.dataset.mixing === "1" ||
    surface.classList.contains("track-card-pending") ||
    !surface.hasAttribute("data-cover-mix")
  ) {
    return;
  }
  const images = coverImages(surface);
  if (!images.length) {
    useFallback(surface);
    return;
  }
  const ready = images.filter((img) => img.complete && img.naturalWidth > 0);
  const pending = images.some((img) => !img.complete);
  if (!ready.length) {
    if (!pending) useFallback(surface);
    return;
  }
  if (pending && ready.length < 3) return;
  surface.dataset.mixing = "1";
  const sampled = await sampleSources(ready);
  surface.dataset.mixing = "0";
  if (!sampled.length || surface.dataset.mix === "1") {
    if (!sampled.length) useFallback(surface);
    return;
  }
  const colours = spreadColours(sampled);
  while (colours.length < 3) colours.push(colours[colours.length - 1]);
  const donor = sampled.reduce((best, colour) => (chromaOf(colour) > chromaOf(best) ? colour : best), sampled[0]);
  const toned = colours.map((colour) => withHue(colour, donor));
  const a = tone(toned[0], 0.04);
  const b = tone(toned[1]);
  const c = tone(toned[2], 0.02);
  const base = tone(mixRgb(mixRgb(toned[0], toned[1], 0.5), toned[2], 0.34), -0.08);
  const shelf = tone(mixRgb(base, [12, 10, 9], 0.28), -0.1);
  surface.style.backgroundImage = "";
  surface.style.setProperty("--mix-a", cssRgb(a, 0.94));
  surface.style.setProperty("--mix-b", cssRgb(b, 0.9));
  surface.style.setProperty("--mix-c", cssRgb(c, 0.94));
  surface.style.setProperty("--mix-base", cssRgb(base));
  surface.style.setProperty("--shelf", cssRgb(shelf));
  surface.classList.add("is-cover-mix");
  surface.dataset.mix = "1";
};

const watchSurface = (surface) => {
  const images = coverImages(surface);
  images.forEach(watchCover);
  if (surface.dataset.watching === "1") {
    paintSurface(surface);
    return;
  }
  surface.dataset.watching = "1";
  const ready = () => paintSurface(surface);
  images.forEach((img) => {
    img.addEventListener("load", ready);
    img.addEventListener("error", ready);
  });
  ready();
};

const paintTrackArt = (root) => {
  const scope = root && root.querySelectorAll ? root : document;
  scope
    .querySelectorAll(".track-card-art, .track-card-band, .book-track-art, .track-backdrop-swatch[data-cover-mix]")
    .forEach(watchSurface);
  if (
    scope.classList &&
    (scope.classList.contains("track-card-art") ||
      scope.classList.contains("track-card-band") ||
      scope.classList.contains("book-track-art") ||
      scope.matches(".track-backdrop-swatch[data-cover-mix]"))
  ) {
    watchSurface(scope);
  }
};

document.addEventListener("DOMContentLoaded", () => paintTrackArt(document));
document.body.addEventListener("htmx:afterSwap", (event) => paintTrackArt(event.detail.elt || document));
document.body.addEventListener("htmx:afterSettle", (event) => paintTrackArt(event.detail.elt || document));
