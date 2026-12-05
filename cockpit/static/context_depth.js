/* Reading depth (FR-CTX2-AC-3, docs/guides/context-and-data.md): how much of the project's folder Rihma read, from
   GET /api/projects/<pid>/context/depth. One segmented bar (read, summarised, listed, skipped, never looked at,
   may hold secrets: the secrets with a shield and a warning mark, never looked at hatched) summing to the whole
   repository, one line per cut file with how much of it was given, and the steps: the folder map's source and a
   cut file given in full. A segment (or its row below the bar) opens the drawer with its files, a page at a time
   (path, size, why; a secret's path and why only), with More. A project built here or never read says so, with its
   step. Classes only (the CSP): context.css. */

import { S, h, fill, icon, api, enc, card, num, button } from "./core.js";
import { segbar, SERIES, STATUS_MARK } from "./charts.js";
import { openDrawer } from "./tracedrawer.js";
import { lede, openSource, kb } from "./data_view.js";
import { datum } from "./words.js";

const LOOK = { read: [SERIES(1), "check", false], summarised: [SERIES(2), "filter", false], listed: [SERIES(3), "list", false],
  skipped: [SERIES(4), "x", false], never_looked: [STATUS_MARK.neutral || SERIES(5), "dashed", true],
  secrets: [STATUS_MARK.warning, "shield", false] };

function fileRows(rows) {
  return rows.map((f) => h("li", { class: "small cd-file" }, h("code", null, f.path),
    f.size !== undefined && f.size !== null ? h("span", { class: "muted" }, " · " + kb(f.size)) : null,
    f.why ? h("span", { class: "muted" }, " · ", datum(f.why)) : null));
}

function openFiles(pid, seg) {
  const list = h("ul", { class: "plain dv-list cd-files" });
  let offset = 0;
  const more = h("div", { class: "cx-actions" });
  const load = async () => {
    const d = await api("GET", "/api/projects/" + enc(pid) + "/context/depth/files?action=" + enc(seg.key) + "&offset=" + offset);
    list.append(...fileRows(d.files));
    offset = d.offset + d.files.length;
    fill(more, d.more ? button("More", { icon: "chevron-down", kind: "small", key: "cd-more:" + seg.key, onclick: () => load() })
      : h("small", { class: "muted" }, num(d.total) + " in all" + (d.note ? ". " + d.note : "")));
    return d;
  };
  openDrawer({ title: seg.label + " · " + num(seg.count), icon: seg.key === "secrets" ? "shield" : "folder", load: async () => {
    const d = await load();
    return { what: seg.key === "secrets" ? "Files that may hold secrets are never read: their path and why only." : d.note || "In path order.",
      body: () => h("div", { class: "dv-facts" }, list, more) };
  } });
}

function segRows(pid, d) {
  return h("ul", { class: "plain cd-segs", "data-control": "context_depth" }, d.segments.filter((s) => s.count).map((s) => h("li", null,
    h("button", { type: "button", class: "dv-row", "data-key": "cd-seg:" + s.key, "data-seg": s.key,
      "aria-label": s.label + ": " + num(s.count) + " files. Open the list", onclick: () => openFiles(pid, s) },
    h("span", { class: "dv-row-t" }, icon(LOOK[s.key][1]), " ", s.label), h("b", null, num(s.count))))));
}

function bar(pid, d) {
  const shown = d.segments.filter((s) => s.count > 0);
  const fig = segbar({ parts: shown.map((s) => ({ value: s.count, label: s.label, color: LOOK[s.key][0], icon: LOOK[s.key][1],
    hatch: LOOK[s.key][2] })), none: "Nothing in the folder map." });
  fig.querySelectorAll(".segp").forEach((el, i) => {
    const s = shown[i];
    if (!s) return;
    el.setAttribute("role", "button");
    el.setAttribute("aria-label", s.label + ": " + num(s.count) + ". Open the list");
    el.dataset.seg = s.key;
    el.addEventListener("click", () => openFiles(pid, s));
    el.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openFiles(pid, s); } });
  });
  return fig;
}

function steps(pid, d) {
  return h("div", { class: "cx-actions" }, (d.how || []).map((s) => s.source
    ? button(s.label, { icon: "folder", kind: "small", key: "cd-how:" + s.source, control: s.control, tip: s.why,
      onclick: () => openSource(pid, s.source) })
    : h("a", { class: "btn small", href: s.href, "data-control": s.control || null, title: s.why }, icon("arrow-right"), " ", s.label)));
}

export function depthCard(pid, focus) {
  const box = h("div", { "data-control": "context_depth", "aria-live": "polite" },
    h("p", { class: "muted small", role: "status" }, "Reading how much of its folder was read…"));
  const el = card({ title: "Reading depth", icon: "layers", id: "cx-depth",
    info: "How much of the project's folder Rihma read: in full, summarised to fit, listed, skipped, never looked at, and files that may hold secrets (never read)." }, box);
  api("GET", "/api/projects/" + enc(pid) + "/context/depth?persona=" + enc(S.persona || "")).then((d) => {
    if (d.state !== "read") { fill(box, lede(d.explain), steps(pid, d)); return; }
    fill(box, lede(d.explain), bar(pid, d), segRows(pid, d),
      d.cut.length ? h("div", null, h("h4", null, "Cut to fit"), h("ul", { class: "plain dv-list" }, d.cut.slice(0, 12).map((c) =>
        h("li", { class: "small" }, h("code", null, c.path), " given " + (c.given_pct === null ? "in part" : c.given_pct + "%"), c.why ? h("span", { class: "muted" }, " · ", datum(c.why)) : null))),
      d.cut.length > 12 ? h("p", { class: "muted small" }, (d.cut.length - 12) + " more cut") : null) : null,
      steps(pid, d));
    if (focus) el.scrollIntoView({ block: "start" });
  }).catch((e) => fill(box, h("p", { class: "note critical" }, e.message)));
  return el;
}
