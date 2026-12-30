/** Accept links dragged in from a browser, or internet shortcut files from a folder. */
export function setUpDrop(onLink) {
  let depth = 0; // dragenter and dragleave also fire for every element inside the page
  const show = (on) => document.body.classList.toggle("dropping", on);

  document.addEventListener("dragenter", (event) => {
    event.preventDefault();
    depth += 1;
    show(true);
  });
  document.addEventListener("dragleave", () => {
    depth -= 1;
    if (depth <= 0) show(false);
  });
  // Without this the browser opens whatever is dropped.
  document.addEventListener("dragover", (event) => event.preventDefault());
  document.addEventListener("drop", async (event) => {
    event.preventDefault();
    depth = 0;
    show(false);
    const link = await readLink(event.dataTransfer);
    if (link) onLink(link);
  });
}

async function readLink(data) {
  const file = [...data.files].find(({ name }) => /\.(url|webloc|txt)$/i.test(name));
  const text = data.getData("text/uri-list") || data.getData("text/plain") || (await file?.text()) || "";
  const links = text.match(/(https?:\/\/[^\s"<>]+|spotify:\w+:\w+)/gi) ?? [];
  // Several songs dragged out of Spotify belong together. Otherwise the first link counts.
  const songs = links.filter((link) => /spotify/i.test(link));
  return songs.length > 1 ? songs.join(" ") : links[0];
}
