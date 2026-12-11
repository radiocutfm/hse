// Presentador: flechas, espacio, clic y F para pantalla completa. La slide va en el hash (#2).
const stage = document.querySelector(".stage");
const slides = [...stage.querySelectorAll(":scope > section:not([hidden])")];
const counter = document.querySelector(".counter");
let current = 0;

function fit() {
  const scale = Math.min(innerWidth / 1920, innerHeight / 1080);
  stage.style.transform = `scale(${scale}) translate(-50%, -50%)`;
}

function show(index) {
  current = Math.max(0, Math.min(slides.length - 1, index));
  slides.forEach((slide, i) => slide.classList.toggle("on", i === current));
  counter.textContent = `${current + 1} / ${slides.length}`;
  history.replaceState(null, "", `#${current + 1}`);
}

addEventListener("keydown", (event) => {
  if (event.key === "Enter" && event.target.closest?.("a[href]")) return;
  if (["ArrowRight", "ArrowDown", "PageDown", " ", "Enter"].includes(event.key)) show(current + 1);
  else if (["ArrowLeft", "ArrowUp", "PageUp", "Backspace"].includes(event.key)) show(current - 1);
  else if (event.key === "Home") show(0);
  else if (event.key === "End") show(slides.length - 1);
  else if (event.key === "f" || event.key === "F") {
    document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen();
  } else return;
  event.preventDefault();
});
addEventListener("click", (event) => {
  if (event.target.closest("a[href]")) return;
  show(current + (event.clientX < innerWidth / 3 ? -1 : 1));
});
addEventListener("resize", fit);
fit();
show((parseInt(location.hash.slice(1), 10) || 1) - 1);
