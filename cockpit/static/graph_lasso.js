/* A selection on the Knowledge graph's map, formalized like a cluster (FR-GRV2-AC-9, M-227).

   Shift and drag on the map draws a rectangle (an SVG rect whose place is attributes, never styles: the CSP) and
   selects the nodes inside it; Shift and click toggles one node; on the keyboard, Space toggles the focused node and
   Escape clears. A selection bar (role toolbar, data-control graph_select) says "N selected" and offers what the
   cluster's panel offers, on a cluster named "Selection" that holds them (cockpit/static/graph_formalize.js): Name as
   a group, Propose as requirements, Make an epic (its requirements and the project's own rules, a business owner's
   or product owner's), and Focus on these, Ask Rihma about these, Clear. Each write is signed there, as on the
   cluster's panel.

     lassoOn(m)   m: {root, vp, view, pos (Map id -> {x, y}), nodeEls (Map id -> g), model}
                  returns {el (the bar), start(event, nodeId?), toggle(id), clear(), ids()} */

import { h, svg, button, say, enc } from "./core.js";
import { nameGroup, propose, epic, epicHolds } from "./graph_formalize.js";

const DRAG = 4;      // pixels before a press becomes a rectangle

function pidOf(model, id) {
  return model.scope === "project" ? model.project : String(id).split("/")[0];
}

async function ask(text) {
  const { openAssistant, send } = await import("./assistant.js");
  openAssistant();
  send(text);
}

export function lassoOn(m) {
  const picked = new Set();
  const rect = svg("rect", { class: "gv-lasso off", x: 0, y: 0, width: 0, height: 0, "aria-hidden": "true" });
  m.vp.append(rect);
  const count = h("span", { class: "gv-sel-n", role: "status", "aria-live": "polite" }, "");
  const one = () => {
    const pids = [...new Set([...picked].map((id) => pidOf(m.model, id)))];
    return pids.length === 1 ? pids[0] : null;
  };
  const st = () => ({ pid: m.model.scope === "project" ? m.model.project : null, model: m.model,
    reload: () => { const pid = one(); location.hash = "#/p/" + enc(pid) + "/graph?cluster=group"; } });
  const pseudo = () => ({ id: "selection", label: "Selection", members: [...picked], mode: "selection" });
  const formal = (fn) => () => {
    if (!picked.size) return;
    if (!one()) { say("These records are in several projects: formalize them from each project's own map.", "warning"); return; }
    fn(st(), pseudo());
  };
  const epicBtn = button("Make an epic", { kind: "small", icon: "check", "data-control": "epic_new", key: "gv-sel-epic", onclick: formal(epic) });
  const bar = h("div", { class: "gv-selbar off", role: "toolbar", "aria-label": "Selected records", "data-control": "graph_select" },
    count,
    button("Formalize", { kind: "small primary", icon: "layers", "data-control": "graph_select", key: "gv-sel-group",
      aria: "Formalize the selection: name it as a group", onclick: formal(nameGroup) }),
    button("Propose as requirements", { kind: "small", icon: "sparkles", "data-control": "graph_propose", key: "gv-sel-propose", onclick: formal(propose) }),
    epicBtn,
    button("Focus on these", { kind: "small quiet", icon: "eye", key: "gv-sel-focus", onclick: () => {
      const first = [...picked][0];
      if (!first) return;
      const pid = pidOf(m.model, first);
      const id = m.model.scope === "project" ? first : String(first).split("/").slice(1).join("/");
      location.hash = (m.model.scope === "project" ? "#/p/" + enc(pid) + "/graph" : "#/graph") + "?focus=" + enc(m.model.scope === "project" ? id : first) + "&hops=1";
    } }),
    button("Ask Rihma about these", { kind: "small quiet", icon: "message-square", key: "gv-sel-ask", onclick: () => {
      const ids = [...picked].slice(0, 8);
      if (ids.length) ask(ids.length === 1 ? "What depends on " + ids[0] + " in the graph?" : "Explain " + ids.join(", ") + " on the graph");
    } }),
    button("Clear", { kind: "small quiet", icon: "x", key: "gv-sel-clear", onclick: () => clear() }));

  function paint() {
    m.nodeEls.forEach((g, k) => g.classList.toggle("picked", picked.has(k)));
    count.textContent = picked.size + " selected";
    bar.classList.toggle("off", !picked.size);
    const held = epicHolds([...picked]);
    epicBtn.classList.toggle("off", !(held.rids.length || held.rules.length));
  }
  function toggle(id) {
    const g = m.nodeEls.get(id);
    if (!g || g.classList.contains("gv-bub") || g.classList.contains("gv-ghost")) return;
    if (picked.has(id)) picked.delete(id); else picked.add(id);
    paint();
  }
  function clear() { picked.clear(); paint(); }
  function world(e) {
    const r = m.root.getBoundingClientRect();
    return { x: (e.clientX - r.left - m.view.x) / m.view.k, y: (e.clientY - r.top - m.view.y) / m.view.k };
  }
  function start(e, nid) {
    e.preventDefault();
    e.stopPropagation();
    const a = world(e);
    let moved = false;
    let box = null;
    m.root.setPointerCapture(e.pointerId);
    const move = (ev) => {
      if (!moved && Math.abs(ev.clientX - e.clientX) + Math.abs(ev.clientY - e.clientY) <= DRAG) return;
      moved = true;
      const b = world(ev);
      box = { x: Math.min(a.x, b.x), y: Math.min(a.y, b.y), w: Math.abs(a.x - b.x), h: Math.abs(a.y - b.y) };
      rect.setAttribute("x", box.x.toFixed(1)); rect.setAttribute("y", box.y.toFixed(1));
      rect.setAttribute("width", box.w.toFixed(1)); rect.setAttribute("height", box.h.toFixed(1));
      rect.classList.remove("off");
    };
    const up = () => {
      m.root.removeEventListener("pointermove", move); m.root.removeEventListener("pointerup", up); m.root.removeEventListener("pointercancel", up);
      rect.classList.add("off");
      if (!moved || !box) { if (nid) toggle(nid); return; }
      m.pos.forEach((p, id) => {
        const g = m.nodeEls.get(id);
        if (!g || g.classList.contains("gv-bub") || g.classList.contains("gv-ghost")) return;
        if (p.x >= box.x && p.x <= box.x + box.w && p.y >= box.y && p.y <= box.y + box.h) picked.add(id);
      });
      paint();
    };
    m.root.addEventListener("pointermove", move); m.root.addEventListener("pointerup", up); m.root.addEventListener("pointercancel", up);
  }
  paint();
  return { el: bar, start, toggle, clear, ids: () => [...picked] };
}
