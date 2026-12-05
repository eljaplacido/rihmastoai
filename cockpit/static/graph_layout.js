/* The organic map's layout (FR-GRV2): clusters settle into places of their own, and each cluster's records settle
   inside it by force, the same picture for the same view every time.

     clusterLayout(nodes, edges, clusters) -> { pos: Map(id -> {x, y, r}), hulls: Map(cluster id -> {cx, cy, r, path}),
                                               width, height }

   1. Every cluster is a circle sized by how many of its records are shown (r = 18 + 12 * sqrt(n)); the circles are
      packed by a golden-angle spiral, the largest first at the centre, each next one at the first spiral point
      where it overlaps none already placed. No randomness: the order is by size, then by id.
   2. Inside a cluster, its records start at seeded places (mulberry32 of a hash of each id) and settle: they push
      each other apart, links inside the cluster pull, a gentle pull holds them to the cluster's centre, and no two
      overlap. A fixed number of steps with a cooling factor, so it ends, and ends the same.
   3. Each cluster's hull is the padded convex hull of its records (a circle for one or two), drawn behind them.
   Links between clusters do not move anything: they are drawn as bundles over the settled places.
   4. (FR-GRV3) A node may carry its own radius ``r`` (a cluster bubble, graph_bubbles.js): its cluster's circle and
      hull make room for it. ``fixed`` ({node id: [x, y]}, the nodes a person dragged into place) keeps those nodes
      where they were put; the others of their cluster step aside, and the hull is drawn around them all. The same
      view with the same pins gives the same picture.

   Pure geometry: no DOM, no styles. */

const STEPS = 140;
const GOLDEN = Math.PI * (3 - Math.sqrt(5));

function hash(s) {
  let h = 2166136261 >>> 0;
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619) >>> 0; }
  return h >>> 0;
}
function mulberry32(a) {
  return function () {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export const radiusOf = (n) => 18 + 12 * Math.sqrt(Math.max(1, n));

function pack(groups) {
  const placed = [];
  groups.forEach((g, i) => {
    if (!i) { placed.push(Object.assign(g, { cx: 0, cy: 0 })); return; }
    for (let k = 1; k < 20000; k++) {
      const d = 9 * Math.sqrt(k);
      const a = k * GOLDEN;
      const cx = Math.cos(a) * d; const cy = Math.sin(a) * d;
      if (placed.every((p) => Math.hypot(p.cx - cx, p.cy - cy) >= p.r + g.r + 44)) {
        placed.push(Object.assign(g, { cx, cy }));
        return;
      }
    }
    placed.push(Object.assign(g, { cx: 0, cy: placed.reduce((m, p) => Math.max(m, p.cy + p.r), 0) + g.r + 44 }));
  });
  return placed;
}

function settle(members, inside, g) {
  const n = members.length;
  const rnd = mulberry32(hash(g.id));
  const P = members.map((id) => {
    const r2 = mulberry32(hash(id) ^ hash(g.id));
    const a = r2() * Math.PI * 2; const d = Math.sqrt(r2()) * g.r * 0.7;
    return { id, x: g.cx + Math.cos(a) * d, y: g.cy + Math.sin(a) * d, vx: 0, vy: 0 };
  });
  if (n === 1) { P[0].x = g.cx; P[0].y = g.cy; return P; }
  rnd();
  const index = new Map(P.map((p, i) => [p.id, i]));
  const links = inside.map((e) => [index.get(e.from), index.get(e.to)]).filter((l) => l[0] !== undefined && l[1] !== undefined);
  const want = Math.max(16, Math.min(34, g.r / Math.sqrt(n) * 1.4));
  let heat = 1;
  const steps = n > 400 ? Math.max(25, Math.floor(STEPS * 160000 / (n * n))) : STEPS;   // a big cluster settles in fewer steps
  for (let s = 0; s < steps; s++) {
    for (let i = 0; i < n; i++) {
      const a = P[i];
      for (let j = i + 1; j < n; j++) {
        const b = P[j];
        let dx = a.x - b.x; let dy = a.y - b.y;
        let d2 = dx * dx + dy * dy;
        if (d2 < 0.01) { dx = (i - j) * 0.1; dy = 0.1; d2 = dx * dx + dy * dy; }
        const f = (want * want) / d2 * 0.9 * heat;
        const d = Math.sqrt(d2);
        a.vx += dx / d * f; a.vy += dy / d * f; b.vx -= dx / d * f; b.vy -= dy / d * f;
      }
    }
    links.forEach(([i, j]) => {
      const a = P[i]; const b = P[j];
      const dx = b.x - a.x; const dy = b.y - a.y; const d = Math.hypot(dx, dy) || 1;
      const f = (d - want) * 0.08 * heat;
      a.vx += dx / d * f; a.vy += dy / d * f; b.vx -= dx / d * f; b.vy -= dy / d * f;
    });
    P.forEach((p) => {
      p.vx += (g.cx - p.x) * 0.02 * heat; p.vy += (g.cy - p.y) * 0.02 * heat;
      const sp = Math.hypot(p.vx, p.vy); const cap = 12 * heat + 0.5;
      if (sp > cap) { p.vx *= cap / sp; p.vy *= cap / sp; }
      p.x += p.vx; p.y += p.vy; p.vx *= 0.5; p.vy *= 0.5;
      const dx = p.x - g.cx; const dy = p.y - g.cy; const d = Math.hypot(dx, dy);
      if (d > g.r - 8) { p.x = g.cx + dx / d * (g.r - 8); p.y = g.cy + dy / d * (g.r - 8); }
    });
    heat *= steps < STEPS ? 0.9 : 0.975;
  }
  return P;
}

function hull(points) {
  const pts = points.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  if (pts.length < 3) return pts;
  const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const lower = []; const upper = [];
  pts.forEach((p) => { while (lower.length >= 2 && cross(lower[lower.length - 2], lower[lower.length - 1], p) <= 0) lower.pop(); lower.push(p); });
  pts.slice().reverse().forEach((p) => { while (upper.length >= 2 && cross(upper[upper.length - 2], upper[upper.length - 1], p) <= 0) upper.pop(); upper.push(p); });
  return lower.slice(0, -1).concat(upper.slice(0, -1));
}

// A hull padded by `pad`: each corner pushed out from the hull's centre, joined by a closed path.
function hullPath(points, cx, cy, pad) {
  const h = hull(points);
  if (h.length < 3) {
    const r = Math.max(pad + 6, ...points.map((p) => Math.hypot(p[0] - cx, p[1] - cy) + pad));
    return { path: "M" + (cx - r) + " " + cy + " a" + r + " " + r + " 0 1 0 " + 2 * r + " 0 a" + r + " " + r + " 0 1 0 " + -2 * r + " 0", r };
  }
  const out = h.map(([x, y]) => { const d = Math.hypot(x - cx, y - cy) || 1; return [x + (x - cx) / d * pad, y + (y - cy) / d * pad]; });
  const r = Math.max(...out.map((p) => Math.hypot(p[0] - cx, p[1] - cy)));
  return { path: "M" + out.map((p) => p[0].toFixed(1) + " " + p[1].toFixed(1)).join(" L") + " Z", r };
}

export function clusterLayout(nodes, edges, clusters, fixed) {
  const members = new Map();
  const own = new Map();
  nodes.forEach((n) => {
    const c = n.cluster || "none";
    if (!members.has(c)) members.set(c, []);
    members.get(c).push(n.id);
    if (n.r) own.set(c, Math.max(own.get(c) || 0, n.r));
  });
  const known = new Map((clusters || []).map((c) => [c.id, c]));
  const groups = [...members.entries()].map(([id, ids]) => ({ id, ids: ids.sort(), r: Math.max(radiusOf(ids.length), (own.get(id) || 0) + 26),
    pad: Math.max(18, (own.get(id) || 0) + 10), info: known.get(id) || null }))
    .sort((a, b) => b.ids.length - a.ids.length || a.id.localeCompare(b.id));
  pack(groups);
  const of = new Map();
  groups.forEach((g) => g.ids.forEach((id) => of.set(id, g.id)));
  const pos = new Map();
  const hulls = new Map();
  groups.forEach((g) => {
    const inside = edges.filter((e) => of.get(e.from) === g.id && of.get(e.to) === g.id);
    const P = settle(g.ids, inside, g);
    P.forEach((p) => pos.set(p.id, { x: p.x, y: p.y, c: g.id }));
    const hp = hullPath(P.map((p) => [p.x, p.y]), g.cx, g.cy, g.pad);
    hulls.set(g.id, { cx: g.cx, cy: g.cy, r: hp.r, path: hp.path, size: g.ids.length, info: g.info });
  });
  let x0 = Infinity; let y0 = Infinity; let x1 = -Infinity; let y1 = -Infinity;
  hulls.forEach((hl) => { x0 = Math.min(x0, hl.cx - hl.r); y0 = Math.min(y0, hl.cy - hl.r - 22); x1 = Math.max(x1, hl.cx + hl.r); y1 = Math.max(y1, hl.cy + hl.r); });
  if (!isFinite(x0)) { x0 = 0; y0 = 0; x1 = 1; y1 = 1; }
  const dx = 60 - x0; const dy = 40 - y0;      // everything moved to positive space, with a margin for labels
  pos.forEach((p) => { p.x += dx; p.y += dy; });
  hulls.forEach((hl) => { hl.cx += dx; hl.cy += dy; hl.path = shift(hl.path, dx, dy); });
  const out = { pos, hulls, of, width: x1 - x0 + 160, height: y1 - y0 + 80 };
  return fixed && Object.keys(fixed).length ? pinned(out, groups, fixed) : out;
}

// The nodes a person put in place stay there; the others of their cluster step aside; the hulls are drawn again.
function pinned(L, groups, fixed) {
  const touched = new Set();
  Object.entries(fixed).forEach(([id, at]) => {
    const p = L.pos.get(id);
    if (!p || !Array.isArray(at) || !isFinite(at[0]) || !isFinite(at[1])) return;
    p.x = at[0]; p.y = at[1]; p.fixed = true;
    touched.add(p.c);
  });
  groups.filter((g) => touched.has(g.id)).forEach((g) => {
    const P = g.ids.map((id) => L.pos.get(id));
    for (let round = 0; round < 3; round++) {
      P.filter((p) => !p.fixed).forEach((p) => {
        P.filter((q) => q.fixed).forEach((q) => {
          const dx = p.x - q.x; const dy = p.y - q.y; const d = Math.hypot(dx, dy);
          if (d >= 22) return;
          const ux = d ? dx / d : 1; const uy = d ? dy / d : 0;
          p.x = q.x + ux * 22; p.y = q.y + uy * 22;
        });
      });
    }
    const hl = L.hulls.get(g.id);
    const hp = hullPath(P.map((p) => [p.x, p.y]), hl.cx, hl.cy, g.pad);
    hl.path = hp.path; hl.r = hp.r;
  });
  L.pos.forEach((p) => { L.width = Math.max(L.width, p.x + 100); L.height = Math.max(L.height, p.y + 60); });
  return L;
}

function shift(path, dx, dy) {
  // the path holds absolute points (M, L) and, for a circle, relative arcs (a): only the absolute pairs move
  if (path.includes(" a")) {
    return path.replace(/^M(-?[\d.]+) (-?[\d.]+)/, (m, x, y) => "M" + (Number(x) + dx).toFixed(1) + " " + (Number(y) + dy).toFixed(1));
  }
  return path.replace(/(-?[\d.]+) (-?[\d.]+)/g, (m, x, y) => (Number(x) + dx).toFixed(1) + " " + (Number(y) + dy).toFixed(1));
}
