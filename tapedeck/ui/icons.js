/** Line icons on a 24 by 24 grid. */
const ICONS = {
  download: "M12 4v11m0 0 4.5-4.5M12 15l-4.5-4.5M5 19.5h14",
  search: "M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13Zm4.8-1.7L20 20",
  bookmark: "M7 4h10a1 1 0 0 1 1 1v15l-6-4.2L6 20V5a1 1 0 0 1 1-1Z",
  clock: "M12 20a8 8 0 1 0 0-16 8 8 0 0 0 0 16Zm0-12.5V12l3 2",
  brush: "M19.5 4.5 11 13m-1.2-.7 2 2c.8 2-1 5.2-7.3 5.2 1.6-1.200 1.200-2.800 1.700-4.600.5-1.900 2.100-2.800 3.600-2.600Z",
  gear: "M10.6 5.8L10.6 3.3L13.4 3.3L13.4 5.8L15.4 6.6L17.2 4.9L19.1 6.8L17.4 8.6L18.2 10.6L20.7 10.6L20.7 13.4L18.2 13.4L17.4 15.4L19.1 17.2L17.2 19.1L15.4 17.4L13.4 18.2L13.4 20.7L10.6 20.7L10.6 18.2L8.6 17.4L6.8 19.1L4.9 17.2L6.6 15.4L5.8 13.4L3.3 13.4L3.3 10.6L5.8 10.6L6.6 8.6L4.9 6.8L6.8 4.9L8.6 6.6ZM12 14.700a2.700 2.700 0 1 0 0-5.400 2.700 2.700 0 0 0 0 5.400Z",
  mini: "M4 6h16v12H4zM12.500 13h5v3h-5z",
  pin: "M9 4h6l-.7 6 3.200 3.500h-11L9.700 10 9 4Zm3 9.500V20",
  minimize: "M6 12h12",
  maximize: "M6.500 6.500h11v11h-11z",
  close: "m7 7 10 10M17 7 7 17",
  clipboard: "M9 5H6.500v15h11V5H15M9 3.500h6v3.500H9z",
  folder: "M4 18.500v-13h5.500l2 2.500H20v10.500z",
  undo: "M8.500 5 4.500 9l4 4M5 9h9a5 5 0 0 1 0 10h-3",
  redo: "m15.500 5 4 4-4 4M19 9h-9a5 5 0 0 0 0 10h3",
  move: "M12 4v16M4 12h16M9.500 6.500 12 4l2.500 2.500m-5 11L12 20l2.500-2.500m-8-8L4 12l2.500 2.500m11-5L20 12l-2.500 2.500",
  grip: "M9 6v.01M9 12v.01M9 18v.01M15 6v.01M15 12v.01M15 18v.01",
  left: "m14 6-6 6 6 6",
  right: "m10 6 6 6-6 6",
  play: "M8 5.500v13l10.500-6.500z",
  note: "M9 17.500V6l9-2v11.500M9 17.500a2.500 2.500 0 1 1-5 0 2.500 2.500 0 0 1 5 0Zm9-2a2.500 2.500 0 1 1-5 0 2.500 2.500 0 0 1 5 0Z",
};

export function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.classList.add("icon");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", ICONS[name]);
  svg.append(path);
  return svg;
}

export function drawIcons() {
  for (const place of document.querySelectorAll("[data-icon]")) place.replaceChildren(icon(place.dataset.icon));
}
