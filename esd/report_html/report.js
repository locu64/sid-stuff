// Every sheet and image is already in the HTML. With scripting disabled the
// circuit index works as normal chapter links and all six sheets stay visible.
const index = document.querySelector(".sheet-index");
const links = [...index.querySelectorAll("a")];
const sheets = [...document.querySelectorAll(".sheet")];

function selectSheet(hash) {
  const all = hash === "#all-sheets";
  for (const link of links) {
    if (link.hash === hash) link.setAttribute("aria-current", "true");
    else link.removeAttribute("aria-current");
  }
  for (const sheet of sheets) sheet.hidden = !all && `#${sheet.id}` !== hash;
}

function followSheet(hash) {
  if (!links.some(link => link.hash === hash)) return;
  selectSheet(hash);
  index.scrollIntoView({block: "start"});
}

selectSheet(links[0].hash);
followSheet(location.hash);
window.addEventListener("hashchange", () => followSheet(location.hash));
document.addEventListener("click", event => {
  const link = event.target.closest('a[href^="#"]');
  if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  // Reveal before native anchor navigation, including repeat clicks on a pin.
  if (links.some(item => item.hash === link.hash)) {
    selectSheet(link.hash);
    requestAnimationFrame(() => index.scrollIntoView({block: "start"}));
  }
});

const chapters = [...document.querySelectorAll("nav a")].map(link => [link, document.querySelector(link.hash)]);
function markChapter() {
  const end = window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 2;
  const current = end ? chapters.at(-1) : chapters.filter(([, section]) => section.getBoundingClientRect().top <= 125).at(-1);
  for (const chapter of chapters) {
    if (chapter === current) chapter[0].setAttribute("aria-current", "location");
    else chapter[0].removeAttribute("aria-current");
  }
}
window.addEventListener("scroll", markChapter, {passive: true});
markChapter();

const viewer = document.querySelector("dialog");
const viewport = document.querySelector("#viewport");
const zoom = document.querySelector("#zoom");
function magnify(x = .5, y = .5) {
  const enlarged = viewport.firstElementChild.classList.toggle("enlarged");
  zoom.textContent = enlarged ? "Fit" : "Zoom in";
  viewport.scrollLeft = viewport.scrollWidth * x - viewport.clientWidth / 2;
  viewport.scrollTop = viewport.scrollHeight * y - viewport.clientHeight / 2;
}
zoom.addEventListener("click", () => magnify());
viewport.addEventListener("click", event => {
  const box = viewport.firstElementChild.getBoundingClientRect();
  magnify((event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height);
});
document.querySelector("#close").addEventListener("click", () => viewer.close());
viewer.addEventListener("click", event => { if (event.target === viewer) viewer.close(); });
viewer.addEventListener("close", () => viewport.replaceChildren());

if (viewer.showModal) {
  for (const art of document.querySelectorAll(".art")) {
    const expand = document.createElement("button");
    expand.type = "button";
    expand.setAttribute("aria-label", `Enlarge: ${art.dataset.title}`);
    expand.setAttribute("aria-haspopup", "dialog");
    expand.addEventListener("click", event => {
      const copy = art.cloneNode(true);
      copy.querySelector("button").remove();
      const box = art.getBoundingClientRect();
      const ratio = box.width / box.height;
      const width = art.querySelector("img")?.naturalWidth || art.querySelector("svg").viewBox.baseVal.width;
      copy.style.setProperty("--fit", `${75 * ratio}dvh`);
      copy.style.setProperty("--zoom", `${width}px`);
      document.querySelector("#viewer-title").textContent = art.dataset.title;
      zoom.textContent = "Zoom in";
      viewport.replaceChildren(copy);
      viewer.showModal();
      viewport.scrollTo(0, 0);
      // Start a wide circuit at the pad. For photographs and layouts, centre
      // the feature the reader tapped rather than the middle of the scan.
      if (viewport.clientWidth < 700 && width > viewport.clientWidth * 1.4) {
        if (art.closest(".sheet, .measurements")) magnify(0);
        else if (event.detail && art.querySelector("img")) {
          magnify((event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height);
        }
      }
    });
    art.append(expand);
  }
}

let collapsed;
window.addEventListener("beforeprint", () => {
  collapsed = [...document.querySelectorAll("details:not([open])")];
  for (const item of collapsed) item.open = true;
});
window.addEventListener("afterprint", () => {
  for (const item of collapsed || []) item.open = false;
});
