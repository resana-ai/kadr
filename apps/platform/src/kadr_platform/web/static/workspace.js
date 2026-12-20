(() => {
  const form = document.querySelector("[data-workspace]");
  if (!form) return;
  const hex = form.querySelector("[data-hex]");
  const picker = form.querySelector("[data-picker]");
  const preview = form.querySelector("[data-preview]");
  const swatches = [...form.querySelectorAll("[data-swatch]")];
  const valid = (value) => /^#[0-9a-fA-F]{6}$/.test(value);
  const channel = (value) => {
    const c = value / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  };
  const rgb = (value) => [1, 3, 5].map((i) => parseInt(value.slice(i, i + 2), 16));
  const luminance = (c) => 0.2126 * channel(c[0]) + 0.7152 * channel(c[1]) + 0.0722 * channel(c[2]);
  const contrast = (a, b) => {
    const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
    return (hi + 0.05) / (lo + 0.05);
  };
  const toHex = (c) => `#${c.map((v) => v.toString(16).padStart(2, "0")).join("")}`;
  const shade = (c, against, minimum, toward) => {
    let step = 0;
    let out = c;
    while (contrast(out, against) < minimum && step < 1) {
      step = Math.min(step + 0.04, 1);
      out = c.map((v, i) => Math.round(v + (toward[i] - v) * step));
    }
    return out;
  };
  const scheme = window.matchMedia("(prefers-color-scheme: dark)");
  const paint = (value) => {
    if (!valid(value)) return;
    const c = rgb(value);
    const white = [255, 255, 255];
    const dark = scheme.matches;
    const surface = dark ? [0x12, 0x15, 0x1f] : white;
    preview.style.setProperty("--p", toHex(shade(c, white, 4.5, [0, 0, 0])));
    preview.style.setProperty("--p-fg", toHex(shade(c, surface, 4.6, dark ? white : [0, 0, 0])));
    preview.style.setProperty("--p-soft", `rgb(${c[0]} ${c[1]} ${c[2]} / ${dark ? 0.16 : 0.12})`);
    for (const swatch of swatches) {
      const on = swatch.dataset.swatch.toLowerCase() === value.toLowerCase();
      swatch.classList.toggle("on", on);
      swatch.setAttribute("aria-checked", on ? "true" : "false");
    }
  };
  for (const swatch of swatches) {
    swatch.style.setProperty("--swatch", swatch.dataset.swatch);
    swatch.addEventListener("click", () => {
      hex.value = swatch.dataset.swatch;
      picker.value = swatch.dataset.swatch.toLowerCase();
      paint(hex.value);
    });
  }
  picker.addEventListener("input", () => {
    hex.value = picker.value.toUpperCase();
    paint(hex.value);
  });
  hex.addEventListener("input", () => {
    if (valid(hex.value)) {
      picker.value = hex.value.toLowerCase();
      paint(hex.value);
    }
  });
  scheme.addEventListener("change", () => paint(valid(hex.value) ? hex.value : picker.value));
  paint(valid(hex.value) ? hex.value : picker.value);
})();
