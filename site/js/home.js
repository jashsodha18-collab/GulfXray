import data from "./data.js";
import { lookThrough } from "./engine.js";
import { field } from "./field.js";
import { calm, drawReading, el, followLight, nameOf, pct, sourcesOf } from "./ui.js";

const $ = (id) => document.getElementById(id);

/* Hero: two lenses slide together over the company they share. */
const optics = $("optics");
const redraw = field($("hero-field"), [...optics.querySelectorAll(".lens")]);
const setLens = (name, value) => optics.style.setProperty(`--${name}`, value);

function converge() {
  const began = performance.now() + 250;
  const step = (now) => {
    const t = Math.min(Math.max((now - began) / 1900, 0), 1);
    setLens("apart", (1 - t) ** 3);
    redraw();
    if (t < 1) requestAnimationFrame(step);
  };
  setLens("apart", 1);
  requestAnimationFrame(step);
}
if (!calm() && !document.hidden) {
  converge();
  if (matchMedia("(hover: hover)").matches) {
    let queued = false;
    $("hero").addEventListener("pointermove", (e) => {
      if (queued) return;
      queued = true;
      requestAnimationFrame(() => {
        queued = false;
        setLens("px", ((e.clientX / innerWidth) * 2 - 1).toFixed(3));
        setLens("py", ((e.clientY / innerHeight) * 2 - 1).toFixed(3));
        redraw();
      });
    }, { passive: true });
  }
}
field($("closing-field"));
followLight();

/* Trace: ETF, holding, then direct and indirect weight side by side. */
const { allocations } = data.portfolios[0];
const result = lookThrough(allocations, data);
const sources = sourcesOf(allocations, data);
const funds = Object.keys(allocations).filter((id) => data.funds[id]);
const owned = Object.keys(allocations).filter((id) => !data.funds[id]);
const SHOWN = 7;
const state = { fund: funds[0], company: result.companies[0].id };

const largest = (fund) => data.funds[fund].lines.filter((l) => l.company)
  .sort((a, b) => b.weight - a.weight).slice(0, SHOWN);

$("sources").replaceChildren(
  ...funds.map((id) => el("button", { type: "button", class: `source glass ${sources[id]}`, "data-source": id,
    onclick: () => { state.fund = id; keepCompany(); drawTrace(); } },
  el("span", { class: "share num" }, pct(allocations[id], 0)), el("b", {}, nameOf(id, data)),
  "Fictional ETF. Open it")),
  el("div", { class: "source glass source-direct", "data-source": "direct" },
    el("span", { class: "share num" }, pct(owned.reduce((sum, id) => sum + allocations[id], 0), 0)),
    el("b", {}, "Shares held directly"),
    owned.map((id) => `${nameOf(id, data)} ${pct(allocations[id], 0)}`).join(", ")));

function keepCompany() {
  const list = largest(state.fund);
  if (!list.some((l) => l.company === state.company)) state.company = list[0].company;
}

function drawTrace() {
  for (const b of $("sources").querySelectorAll("button")) {
    b.setAttribute("aria-pressed", String(b.dataset.source === state.fund));
  }
  $("sources").querySelector(".source-direct").dataset.idle = String(!allocations[state.company]);
  $("inside").textContent = `Inside ${nameOf(state.fund, data)}`;
  const count = data.funds[state.fund].lines.filter((l) => l.company).length;
  $("inside-note").textContent = `Its ${SHOWN} largest of ${count} companies, by weight in the fund.`;
  const list = $("holdings");
  if (list.dataset.fund !== state.fund) {
    list.dataset.fund = state.fund;
    list.replaceChildren(...largest(state.fund).map((l) => el("li", {}, el("button",
      { type: "button", class: "holding", "data-company": l.company,
        onclick: () => { state.company = l.company; drawTrace(); } },
      el("span", {}, l.name), el("span", { class: "num" }, pct(l.weight, 1))))));
  }
  for (const b of list.querySelectorAll("button")) {
    b.setAttribute("aria-pressed", String(b.dataset.company === state.company));
  }
  $("trace-status").textContent = drawReading($("reading"), { id: state.company, result, allocations, data });
  drawThreads(!calm());
}

/** Bands from each source, through the holding, to the reading. Width is exposure. */
function drawThreads(animate) {
  const svg = $("threads");
  const box = svg.getBoundingClientRect();
  // Wide: three columns. Tablet: sources above, list and reading side by side. Phone: one stack.
  const down = matchMedia("(max-width: 71.25em)").matches;
  const stacked = matchMedia("(max-width: 51.25em)").matches;
  const row = $("holdings").querySelector("[aria-pressed=true]").getBoundingClientRect();
  const card = $("holdings").parentElement.getBoundingClientRect();
  const target = $("reading").getBoundingClientRect();
  const parts = result.parts.filter((p) => p.company === state.company)
    .sort((a, b) => sources[a.instrument].localeCompare(sources[b.instrument]));
  const width = (p) => Math.max(p.exposure * 110, 1.5);
  const total = parts.reduce((sum, p) => sum + width(p) + 2, -2);
  const across = row.left + row.width / 2 - total / 2;
  const along = row.top + row.height / 2 - total / 2;
  let offset = 0;
  const curve = (x1, y1, x2, y2, vertical = down) => {
    const [a, b] = vertical ? [[x1, (y1 + y2) / 2], [x2, (y1 + y2) / 2]] : [[(x1 + x2) / 2, y1], [(x1 + x2) / 2, y2]];
    return `M${x1} ${y1}C${a} ${b} ${x2} ${y2}`;
  };
  const paths = [];
  for (const p of parts) {
    const from = $("sources").querySelector(`[data-source="${p.direct ? "direct" : p.instrument}"]`).getBoundingClientRect();
    const x = across + offset + width(p) / 2;
    const y = along + offset + width(p) / 2;
    offset += width(p) + 2;
    const L = box.left;
    const T = box.top;
    const enter = down
      ? curve(from.left + from.width / 2 - L, from.bottom - T, x - L, (stacked ? row.top : card.top + 4) - T)
      : curve(from.right - L, from.top + from.height / 2 - T, row.left - L, y - T);
    const leave = stacked ? curve(x - L, row.bottom - T, x - L, target.top - T)
      : curve(row.right - L, y - T, target.left - L,
        Math.min(Math.max(y, target.top + 30), target.bottom - 30) - T, false);
    const legs = [enter, leave];
    legs.forEach((d, i) => {
      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      path.setAttribute("d", d);
      path.setAttribute("class", sources[p.instrument]);
      path.setAttribute("stroke-width", width(p));
      path.setAttribute("pathLength", 1);
      if (animate) {
        path.setAttribute("stroke-dasharray", 1);
        path.animate([{ strokeDashoffset: 1 }, { strokeDashoffset: 0 }],
          { duration: 380, delay: i * 300, fill: "backwards", easing: "ease-in-out" })
          .finished.then(() => path.removeAttribute("stroke-dasharray"), () => {});
      }
      paths.push(path);
    });
  }
  svg.replaceChildren(...paths);
}

drawTrace();
// An observer always reports once at the start; redrawing then would cut the animation short.
const sizeOf = () => `${$("stage").offsetWidth} ${$("stage").offsetHeight}`;
let drawnSize = sizeOf();
new ResizeObserver(() => {
  if (sizeOf() === drawnSize) return;
  drawnSize = sizeOf();
  drawThreads(false);
}).observe($("stage"));
document.fonts?.ready.then(() => drawThreads(false));
