// Portfolio arithmetic. Mirrors the Python engine in core/, which is the
// reference; tests/test_site.py checks that both give the same numbers.
// All weights are decimals: 0.25 means 25%.

const EPSILON = 1e-9;

/** E(j) = sum of allocation x weight, plus direct holdings. */
export function lookThrough(allocations, data) {
  const parts = [];
  for (const [id, allocation] of Object.entries(allocations)) {
    if (allocation <= 0) continue;
    const fund = data.funds[id];
    if (!fund) {
      parts.push({ instrument: id, company: id, bucket: "Disclosed securities", weight: 1,
        allocation, exposure: allocation, direct: true });
      continue;
    }
    let disclosed = 0;
    for (const line of fund.lines) {
      disclosed += line.weight;
      parts.push({ instrument: id, company: line.company, bucket: line.bucket,
        weight: line.weight, allocation, exposure: allocation * line.weight, direct: false });
    }
    const rest = 1 - disclosed;
    if (Math.abs(rest) > EPSILON) {
      parts.push({ instrument: id, company: null,
        bucket: rest > 0 ? "Undisclosed" : "Rounding excess", weight: rest, allocation,
        exposure: allocation * rest, direct: false });
    }
  }

  const totals = new Map();
  const buckets = {};
  for (const p of parts) {
    buckets[p.bucket] = (buckets[p.bucket] || 0) + p.exposure;
    if (!p.company) continue;
    const row = totals.get(p.company) || { id: p.company, direct: 0, indirect: 0, sources: 0 };
    row[p.direct ? "direct" : "indirect"] += p.exposure;
    row.sources += 1;
    totals.set(p.company, row);
  }
  const companies = [...totals.values()]
    .map((r) => ({ ...r, total: r.direct + r.indirect, ...data.companies[r.id] }))
    .sort((a, b) => b.total - a.total || a.name.localeCompare(b.name));
  return { parts, companies, buckets, undisclosed: buckets.Undisclosed || 0 };
}

/** HHI and effective holdings, as a range when part of the portfolio is unknown. */
export function concentration(result) {
  const weights = result.companies.map((c) => c.total);
  const low = weights.reduce((sum, w) => sum + w * w, 0);
  const largest = weights[0] || 0;
  const high = low - largest ** 2 + (largest + result.undisclosed) ** 2;
  const top = (n) => weights.slice(0, n).reduce((sum, w) => sum + w, 0);
  return { hhiLow: low, hhiHigh: high, effectiveLow: high ? 1 / high : 0,
    effectiveHigh: low ? 1 / low : 0, exact: high - low < EPSILON,
    top1: top(1), top5: top(5), top10: top(10) };
}

/** Exposure by "group", "market" or "country", with unknown weight kept visible. */
export function groupBy(result, field) {
  const known = new Map();
  for (const c of result.companies) known.set(c[field], (known.get(c[field]) || 0) + c.total);
  const rows = [...known].map(([name, total]) => ({ name, total, known: true }))
    .sort((a, b) => b.total - a.total);
  for (const [name, total] of Object.entries(result.buckets)) {
    if (name !== "Disclosed securities") rows.push({ name, total, known: false });
  }
  return rows;
}

/** Sum of the smaller weight in every company both funds hold. */
export function overlap(idA, idB, data) {
  const weights = (id) => {
    const map = new Map();
    for (const l of data.funds[id].lines) {
      if (l.company) map.set(l.company, (map.get(l.company) || 0) + l.weight);
    }
    return map;
  };
  const a = weights(idA);
  const b = weights(idB);
  const shared = [...a].filter(([id]) => b.has(id)).map(([id, w]) => ({
    id, name: data.companies[id].name, a: w, b: b.get(id), shared: Math.min(w, b.get(id)),
  })).sort((x, y) => y.shared - x.shared);
  return { shared, value: shared.reduce((sum, s) => sum + s.shared, 0),
    observedOnly: !(data.funds[idA].complete && data.funds[idB].complete) };
}

/** Set one position and scale the others in proportion, so the total stays 100%. */
export function shift(allocations, id, weight) {
  const others = Object.entries(allocations).filter(([k, v]) => k !== id && v > 0);
  const rest = others.reduce((sum, [, v]) => sum + v, 0);
  const next = Object.fromEntries(others.map(([k, v]) => [k, (v / rest) * (1 - weight)]));
  return { ...next, [id]: weight };
}
