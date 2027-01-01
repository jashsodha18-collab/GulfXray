// Shared pieces: element helper, glass reflection, the reading and the plate.

// The tiny nudge makes halves round up: 32.05 is stored as 32.0499999…
export const pct = (v, digits = 1) => `${(v * 100 + 1e-9).toFixed(digits)}%`;

export const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Create an element. Text is always set as text, never parsed as HTML. */
export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key === "style") Object.assign(node.style, value);
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value !== undefined && value !== false) node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.filter((c) => c !== null && c !== undefined));
  return node;
}

export const nameOf = (id, data) => (data.funds[id] || data.companies[id]).name;

/** Colour class for each position: shares held directly, first fund, second fund. */
export function sourcesOf(allocations, data) {
  const funds = Object.keys(allocations).filter((id) => data.funds[id]);
  return Object.fromEntries(Object.keys(allocations).map((id) =>
    [id, data.funds[id] ? (id === funds[0] ? "source-a" : "source-b") : "source-direct"]));
}

/** Reflections on glass follow the pointer. Nothing moves until the visitor does. */
export function followLight() {
  if (calm() || !matchMedia("(hover: hover)").matches) return;
  let queued = false;
  addEventListener("pointermove", (e) => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => {
      queued = false;
      const glass = [...document.querySelectorAll(".glass")];
      const boxes = glass.map((g) => g.getBoundingClientRect());
      glass.forEach((g, i) => {
        const x = Math.min(Math.max((e.clientX - boxes[i].left) / boxes[i].width, 0), 1);
        g.style.setProperty("--light-x", `${x * 100}%`);
      });
    });
  }, { passive: true });
}

/** One company, with direct and indirect weight side by side on one scale. */
export function drawReading(host, { id, result, allocations, data }) {
  const company = result.companies.find((c) => c.id === id);
  const sources = sourcesOf(allocations, data);
  const peak = Math.max(...result.companies.map((c) => Math.max(c.direct, c.indirect)));
  const parts = result.parts.filter((p) => p.company === id)
    .sort((a, b) => b.direct - a.direct || sources[a.instrument].localeCompare(sources[b.instrument]));
  const column = (label, value, segments) => {
    const stack = el("div", { class: "stack", style: { height: pct(value / peak * 0.66, 3) } },
      ...segments.map((p) => el("i", { class: sources[p.instrument], style: { flexGrow: p.exposure * 1000 } })));
    return el("div", {}, el("div", { class: "shaft" }, el("p", { class: "value num" }, pct(value, 2)), stack),
      el("p", { class: "label" }, label));
  };
  const columns = el("div", { class: "columns" },
    column("Held directly", company.direct, parts.filter((p) => p.direct)),
    column("Held through funds", company.indirect, parts.filter((p) => !p.direct).reverse()));
  let verdict;
  if (!company.direct) verdict = `A statement would not list this company, yet it is ${pct(company.total, 2)} of the portfolio.`;
  else if (!company.indirect) verdict = "No fund in this portfolio is known to hold it.";
  else verdict = `A statement would show ${pct(company.direct, 2)}. The funds add ${pct(company.indirect, 2)}.`;
  host.replaceChildren(
    el("h3", {}, company.name),
    el("p", { class: "code soft" }, `${id}, fictional. ${company.group}, ${company.market}`),
    columns,
    el("dl", { class: "routes" },
      ...parts.map((p) => el("div", { class: sources[p.instrument] }, el("i", { class: "dot", "aria-hidden": "true" }),
        el("dt", {}, p.direct ? "Held directly" : nameOf(p.instrument, data),
          p.direct ? null : el("small", {}, `${pct(p.allocation, 0)} of portfolio × ${pct(p.weight, 1)} of fund`)),
        el("dd", { class: "num" }, pct(p.exposure, 2)))),
      el("div", { class: "total" }, el("dt", {}, "Total known exposure"), el("dd", { class: "num" }, pct(company.total, 2)))),
    el("p", { class: "verdict" }, verdict));

  const now = [company.direct, company.indirect];
  if (host.shown && !calm()) {
    columns.querySelectorAll(".stack").forEach((s, i) => {
      if (now[i] && now[i] !== host.shown[i]) {
        s.animate([{ transform: `scaleY(${host.shown[i] / now[i]})` }, { transform: "none" }],
          { duration: 420, easing: "cubic-bezier(.2,.8,.2,1)" });
      }
    });
  }
  host.shown = now;
  return `${company.name}: ${pct(company.direct, 2)} held directly, ${pct(company.indirect, 2)} through funds, ${pct(company.total, 2)} in total.`;
}

/**
 * Columns are instruments (width = allocation). Blocks are what is inside
 * (height = weight). So the area of a block is its share of the portfolio.
 */
export function drawPlate(host, { result, allocations, data, traced, onTrace }) {
  const sources = sourcesOf(allocations, data);
  const rank = new Map(result.companies.map((c, i) => [c.id, i]));
  const order = (p) => (p.company ? rank.get(p.company) : p.bucket === "Undisclosed" ? 999 : 900);
  const layer = el("div", { class: "layer" });
  for (const [id, allocation] of Object.entries(allocations)) {
    if (allocation <= 0) continue;
    const column = el("div", { class: `col ${sources[id]}`, style: { width: pct(allocation, 4) } });
    const parts = result.parts.filter((p) => p.instrument === id && p.weight > 0)
      .sort((a, b) => order(a) - order(b));
    for (const p of parts) {
      const name = p.company ? data.companies[p.company].name : p.bucket;
      const kind = p.bucket === "Undisclosed" ? " hidden-weight" : p.company ? "" : " minor";
      const label = p.direct ? `${name}: ${pct(p.exposure, 2)} of the portfolio, held directly`
        : `${name}: ${pct(p.exposure, 2)} of the portfolio, inside ${nameOf(id, data)}`;
      column.append(el(p.company ? "button" : "div", {
        class: `block${kind}`, title: label, "data-company": p.company || undefined,
        "data-name": name, "data-value": pct(p.exposure), "data-short": pct(p.exposure, 0),
        ...(p.company ? { type: "button", "aria-label": label, onclick: () => onTrace(p.company) } : {}),
        style: { flexGrow: p.weight * 1000 },
      }));
    }
    layer.append(column);
  }
  host.replaceChildren(layer);
  markTraced(host, traced);
  host.fitObserver?.disconnect();
  host.fitObserver = new ResizeObserver(() => fitLabels(host));
  host.fitObserver.observe(host);
}

export function markTraced(host, id) {
  for (const b of host.querySelectorAll("button.block")) {
    b.classList.toggle("traced", b.dataset.company === id);
    b.setAttribute("aria-pressed", String(b.dataset.company === id));
  }
  fitLabels(host); // the traced label is bolder, so it may no longer fit
}

/** Print a label only where the whole of it fits; the title and reading carry the rest. */
function fitLabels(host) {
  const sample = host.querySelector(".block");
  const line = sample ? Math.max(17, parseFloat(getComputedStyle(sample).fontSize) * 1.13) : 17;
  for (const b of host.querySelectorAll(".block")) {
    b.replaceChildren();
    const { clientWidth: width, clientHeight: height } = b;
    if (height < line) continue;
    const name = el("span", {}, b.dataset.name);
    const value = el("span", { class: "num" }, b.dataset.value);
    const short = el("span", { class: "num" }, b.dataset.short);
    for (const attempt of [[name, value], [name], [value], [short]]) {
      b.replaceChildren(...attempt);
      if (b.scrollWidth <= width) break;
      b.replaceChildren();
    }
  }
}
