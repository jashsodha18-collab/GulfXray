// Lines of water that bend where they pass through a lens. Decoration only.

const GAP = 23;

function bend(x, y, lenses) {
  for (const l of lenses) {
    const dx = x - l.x;
    const dy = y - l.y;
    const r = Math.hypot(dx, dy) / l.r;
    if (r < 1) {
      const k = 1 + 0.62 * (1 - r);
      x = l.x + dx * k;
      y = l.y + dy * k;
    }
  }
  return [x, y];
}

/** Returns a redraw function. `lensElements` are round elements above the canvas. */
export function field(canvas, lensElements = []) {
  const ctx = canvas.getContext("2d");
  const draw = () => {
    const box = canvas.getBoundingClientRect();
    const ratio = Math.min(devicePixelRatio || 1, 2);
    const [w, h] = [Math.round(box.width * ratio), Math.round(box.height * ratio)];
    if (!w || !h) return;
    if (canvas.width !== w || canvas.height !== h) Object.assign(canvas, { width: w, height: h });
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, box.width, box.height);
    const lenses = lensElements.map((e) => {
      const b = e.getBoundingClientRect();
      return { x: b.left - box.left + b.width / 2, y: b.top - box.top + b.height / 2,
        r: b.width / 2, color: getComputedStyle(e).getPropertyValue("--lit") };
    });
    const lines = new Path2D();
    for (let y0 = -GAP * 2; y0 < box.height + GAP * 2; y0 += GAP) {
      for (let x = -10; x <= box.width + 10; x += 7) {
        const y = y0 + 17 * Math.sin(x * 0.0042 + y0 * 0.009) + 9 * Math.sin(x * 0.0097 - y0 * 0.021 + 1.7);
        lines[x === -10 ? "moveTo" : "lineTo"](...bend(x, y, lenses));
      }
    }
    ctx.lineWidth = 1;
    ctx.strokeStyle = "rgba(190, 232, 236, .17)";
    ctx.stroke(lines);
    for (const l of lenses) {
      ctx.save();
      ctx.beginPath();
      ctx.arc(l.x, l.y, l.r, 0, 7);
      ctx.clip();
      ctx.globalAlpha = 0.5;
      ctx.strokeStyle = l.color;
      ctx.stroke(lines);
      ctx.restore();
    }
  };
  new ResizeObserver(draw).observe(canvas);
  draw();
  return draw;
}
