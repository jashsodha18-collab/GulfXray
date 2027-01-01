import data from "./data.js";
import { concentration, groupBy, lookThrough, overlap, shift } from "./engine.js";
import { field } from "./field.js";
import { drawPlate, drawReading, el, followLight, markTraced, nameOf, pct, sourcesOf } from "./ui.js";

const $ = (id) => document.getElementById(id);
const state = { portfolio: 0, traced: null, field: "group", pair: [], whatIf: null };
let base;

const current = () => data.portfolios[state.portfolio];
const range = (low, high, show) => (show(low) === show(high) ? show(low) : `${show(low)} to ${show(high)}`);
// From the two figures as printed, so every row adds up on the page.
const change = (from, to) => {
  const v = parseFloat(pct(to)) - parseFloat(pct(from));
  return Math.abs(v) < .05 ? "0.0" : `${v > 0 ? "+" : "−"}${Math.abs(v).toFixed(1)}`;
};
const day = (iso) => new Date(iso).toLocaleDateString("en-GB",
  { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }).replaceAll(" ", "\u00a0");

function choosePortfolio(index) {
  state.portfolio = index;
  const { allocations } = current();
  base = lookThrough(allocations, data);
  state.traced = base.companies[0].id;
  const funds = Object.keys(allocations).filter((id) => data.funds[id]);
  state.pair = [funds[0], funds[1]];
  state.whatIf = { id: funds[0], weight: allocations[funds[0]] };
  $("reading").shown = null;
  drawPortfolio();
  drawTrace();
  drawConcentration();
  drawOverlap();
  drawWhatIf(true);
}

function trace(id) {
  state.traced = id;
  markTraced($("plate"), id);
  for (const b of document.querySelectorAll("#ranking .bar-row")) {
    b.setAttribute("aria-pressed", String(b.dataset.company === id));
  }
  drawTrace();
  $("trace-status").textContent = $("reading").summary;
}

function switchPortfolio(index) {
  choosePortfolio(index);
  $("trace-status").textContent = `${current().name}. ${$("reading").summary}`;
}

function drawPortfolio() {
  const { allocations, name, intro } = current();
  const entries = Object.entries(allocations);
  const sources = sourcesOf(allocations, data);
  $("intro").replaceChildren(el("strong", {}, `${name}. `), `${intro} Select a block to trace that company.`);
  $("heads").replaceChildren(...entries.map(([id, share], i) => el("div",
    { style: { width: pct(share, 4) } }, el("b", { class: "num" }, pct(share, 0)),
    el("span", { class: "name" }, nameOf(id, data)),
    el("span", { class: "letter" }, String.fromCharCode(65 + i)))));
  $("key").replaceChildren(...entries.map(([id], i) =>
    el("li", {}, `${String.fromCharCode(65 + i)}: ${nameOf(id, data)}`)));
  drawPlate($("plate"), { result: base, allocations, data, traced: state.traced, onTrace: trace });
  $("legend-lead").hidden = base.undisclosed === 0;

  const funds = entries.map(([id]) => id).filter((id) => data.funds[id]);
  $("swatches").replaceChildren(
    el("li", { class: "source-direct" }, el("i", { class: "dot" }), "Held directly"),
    ...funds.map((id) => el("li", { class: sources[id] }, el("i", { class: "dot" }), nameOf(id, data))));

  const most = base.companies[0].total;
  const order = ["source-direct", "source-a", "source-b"];
  $("ranking").replaceChildren(...base.companies.slice(0, 10).map((c) => {
    const parts = base.parts.filter((p) => p.company === c.id)
      .sort((a, b) => order.indexOf(sources[a.instrument]) - order.indexOf(sources[b.instrument]));
    return el("li", {}, el("button", { type: "button", class: "bar-row", "data-company": c.id,
      "aria-pressed": String(c.id === state.traced), onclick: () => trace(c.id) },
    el("span", {}, c.name),
    el("span", { class: "track", "aria-hidden": "true" }, ...parts.map((p) =>
      el("i", { class: sources[p.instrument], style: { width: pct(p.exposure / most, 2) } }))),
    el("span", { class: "num" }, pct(c.total))));
  }));
  $("ranking-note").textContent =
    `The ten largest of ${base.companies.length} known companies. Select one to trace it.`;
}

function drawTrace() {
  const { allocations } = current();
  $("reading").summary = drawReading($("reading"), { id: state.traced, result: base, allocations, data });
  const c = base.companies.find((x) => x.id === state.traced);
  $("plate-reading").replaceChildren(el("strong", {}, c.name), el("span", { class: "num" },
    `${pct(c.total, 2)} of the portfolio: ${pct(c.direct, 2)} held directly, ${pct(c.indirect, 2)} through funds`));
  $("callout-name").textContent = c.name;
  $("callout-direct").textContent = pct(c.direct, 2);
  $("callout-indirect").textContent = pct(c.indirect, 2);
}

function drawConcentration() {
  for (const b of $("fields").children) {
    b.setAttribute("aria-pressed", String(b.dataset.field === state.field));
  }
  const rows = groupBy(base, state.field);
  const most = Math.max(...rows.map((r) => r.total));
  $("groups").replaceChildren(...rows.map((r) => el("li", { class: "bar-row" },
    el("span", {}, r.name),
    el("span", { class: "track", "aria-hidden": "true" }, el("i", {
      class: r.known ? "" : r.name === "Undisclosed" ? "lead" : "minor",
      style: { width: pct(r.total / most, 2) } })),
    el("span", { class: "num" }, pct(r.total)))));
  const c = concentration(base);
  const facts = [
    ["Five largest known companies", pct(c.top5)], ["Ten largest known companies", pct(c.top10)],
    ["Known contents", pct(1 - base.undisclosed)],
    ["HHI (0 is spread out, 1 is a single holding)", range(c.hhiLow, c.hhiHigh, (v) => v.toFixed(3))],
    ["Effective number of holdings", range(c.effectiveLow, c.effectiveHigh, (v) => v.toFixed(1))],
  ];
  $("facts").replaceChildren(...facts.map(([k, v]) => el("div", {}, el("dt", {}, k), el("dd", { class: "num" }, v))));
  $("facts-note").textContent = c.exact
    ? `${base.companies.length} companies, but the weights are so uneven that the portfolio is as concentrated as about ${c.effectiveLow.toFixed(0)} equal holdings.`
    : `${pct(base.undisclosed)} of this portfolio is undisclosed, so the last two figures are ranges and the first two count known holdings only. One end of each range assumes the hidden part is spread very thinly. The other assumes it is all in the largest company.`;
}

function drawOverlap() {
  const [a, b] = state.pair;
  $("fund-a").value = a;
  $("fund-b").value = b;
  if (a === b) {
    $("overlap").replaceChildren(el("p", { class: "warn" }, "Choose two different funds to compare them."));
    return;
  }
  const o = overlap(a, b, data);
  const notes = [a, b].filter((id) => !data.funds[id].complete).map((id) =>
    `${data.funds[id].name} discloses ${pct(data.funds[id].coverage)} of its holdings, so the true overlap may be higher.`);
  if (data.funds[a].asOf !== data.funds[b].asOf) {
    notes.push(`The two funds’ holdings have different dates: ${day(data.funds[a].asOf)} and ${day(data.funds[b].asOf)}.`);
  }
  const kind = o.observedOnly ? "Observed overlap" : "Overlap";
  if (!o.shared.length) {
    $("overlap").replaceChildren(
      el("div", { class: "shared-sum" }, el("p", { class: "display num" }, pct(o.value)),
        el("p", {}, `${kind}. No company appears in the published holdings of both funds.`)),
      ...notes.map((n) => el("p", { class: "warn" }, n)));
    return;
  }
  const most = Math.max(...o.shared.flatMap((s) => [s.a, s.b]));
  const wing = (side, weight, shared) => el("td", { class: `${side} num` }, el("div", { class: "wing" },
    el("b", {}, pct(weight)), el("span", { "aria-hidden": "true" },
      el("i", { style: { width: pct(shared / most, 2) } }),
      weight > shared ? el("i", { style: { width: pct((weight - shared) / most, 2) } }) : null)));
  $("overlap").replaceChildren(
    el("div", { class: "shared-sum" }, el("p", { class: "display num" }, pct(o.value)),
      el("p", {}, `${kind} across ${o.shared.length} shared ${o.shared.length === 1 ? "company" : "companies"}. Dark bars mark the part both funds have in common.`)),
    ...notes.map((n) => el("p", { class: "warn" }, n)),
    el("table", { class: "wings" },
      el("caption", { class: "unseen" }, "Weight of each shared company in the two funds"),
      el("thead", {}, el("tr", {}, el("th", { scope: "col", class: "left" }, data.funds[a].name),
        el("th", { scope: "col", class: "mid" }, "Company"),
        el("th", { scope: "col", class: "right" }, data.funds[b].name))),
      el("tbody", {}, ...o.shared.map((s) => el("tr", {}, wing("left", s.a, s.shared),
        el("th", { scope: "row", class: "mid" }, s.name), wing("right", s.b, s.shared))))));
}

function drawWhatIf(rebuild = false) {
  const { allocations } = current();
  if (rebuild) {
    $("position").replaceChildren(...Object.keys(allocations).map((id) =>
      el("option", { value: id }, nameOf(id, data))));
  }
  const { id, weight } = state.whatIf;
  $("position").value = id;
  $("weight").value = Math.round(weight * 100);
  $("weight").setAttribute("aria-valuetext", pct(weight, 0));
  $("weight-value").textContent = pct(weight, 0);
  const next = lookThrough(shift(allocations, id, weight), data);
  const [was, now] = [concentration(base), concentration(next)];
  const rows = [
    ["Largest known company", was.top1, now.top1], ["Five largest known companies", was.top5, now.top5],
    ["Ten largest known companies", was.top10, now.top10],
    ["Known contents", 1 - base.undisclosed, 1 - next.undisclosed],
    ...groupBy(base, "market").filter((g) => g.known).slice(0, 2).map((g) => [g.name, g.total,
      groupBy(next, "market").find((n) => n.name === g.name)?.total || 0]),
  ];
  $("what-if").replaceChildren(...rows.map(([name, a, b]) => el("tr", {},
    el("th", { scope: "row" }, name), el("td", {}, pct(a)), el("td", {}, pct(b)),
    el("td", {}, change(a, b)))));
  const moved = Math.abs(weight - allocations[id]) > 1e-9;
  $("what-if-note").textContent = moved
    ? `${nameOf(id, data)} at ${pct(weight, 0)} instead of ${pct(allocations[id], 0)}.`
    : "Move the slider to see what would change.";
  return `Largest known company: ${pct(was.top1)} now, ${pct(now.top1)} what if. Known contents: ${pct(1 - base.undisclosed)} now, ${pct(1 - next.undisclosed)} what if.`;
}

/** Tell screen readers the result once the slider rests, not at every step. */
let resting;
function changeWhatIf() {
  const summary = drawWhatIf();
  clearTimeout(resting);
  resting = setTimeout(() => { $("what-if-status").textContent = summary; }, 500);
}

function announceOverlap() {
  $("overlap-status").textContent = [...$("overlap").querySelectorAll(".shared-sum p, .warn")]
    .map((p) => p.textContent).join(" ");
}

$("choices").replaceChildren(...data.portfolios.map((p, i) => el("label", {},
  el("input", { type: "radio", name: "portfolio", checked: i === 0, onchange: () => switchPortfolio(i) }), p.name)));
for (const [n, id] of ["fund-a", "fund-b"].entries()) {
  $(id).replaceChildren(...Object.entries(data.funds).map(([key, f]) => el("option", { value: key }, f.name)));
  $(id).addEventListener("change", (e) => { state.pair[n] = e.target.value; drawOverlap(); announceOverlap(); });
}
for (const b of $("fields").children) {
  b.addEventListener("click", () => { state.field = b.dataset.field; drawConcentration(); });
}
$("position").addEventListener("change", (e) => {
  state.whatIf = { id: e.target.value, weight: current().allocations[e.target.value] };
  changeWhatIf();
});
$("weight").addEventListener("input", (e) => {
  state.whatIf.weight = e.target.value / 100;
  changeWhatIf();
});
$("reset").addEventListener("click", () => {
  state.whatIf.weight = current().allocations[state.whatIf.id];
  changeWhatIf();
});
choosePortfolio(0);
document.fonts?.ready.then(() => markTraced($("plate"), state.traced));
field($("head-field"));
field($("what-if-field"));
followLight();
