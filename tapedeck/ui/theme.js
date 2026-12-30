const root = document.documentElement;

export function applyTheme({ appearance, accent }) {
  root.dataset.appearance = appearance;
  if (accent) root.style.setProperty("--accent", accent);
  else root.style.removeProperty("--accent");
  root.style.setProperty("--on-accent", isLight(currentAccent()) ? "#1a1c1b" : "#ffffff");
}

/** The accent in use as #rrggbb, whichever CSS notation the theme wrote it in. */
export function currentAccent() {
  const probe = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const swatch = document.createElement("i");
  swatch.style.color = "var(--accent)";
  document.body.append(swatch);
  probe.fillStyle = getComputedStyle(swatch).color;
  swatch.remove();
  probe.fillRect(0, 0, 1, 1);
  const [r, g, b] = probe.getImageData(0, 0, 1, 1).data;
  return "#" + [r, g, b].map((channel) => channel.toString(16).padStart(2, "0")).join("");
}

function isLight(hex) {
  const [r, g, b] = [1, 3, 5].map((start) => {
    const channel = parseInt(hex.slice(start, start + 2), 16) / 255;
    return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
  });
  // The luminance at which black and white text have equal contrast.
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.179;
}
