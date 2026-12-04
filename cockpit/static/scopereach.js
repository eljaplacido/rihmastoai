/* Platform-wide settings in Settings, Where each setting applies (FR-TM3-AC-9/10; scope_reach_routes.py):
   - the Gnomon row: the Gnomon installed here beside the latest release read (when, from where), the projects that last
     ran an older one, and Check now, which reads the release list again. "Not measured" says why; never "0" or failed.
   - "Preview for all projects" on a row set for all projects (modules, IT checks, runners, roads, automations, models):
     which projects a change would reach and which keep their own, and why. It changes nothing; the row's own Change
     link changes it. */

import { h, fill, icon, chip, api, button, AuthError } from "./core.js";
import { pick, datum } from "./words.js";

export const REACH = ["modules", "itops", "runners", "roads", "automations", "models"];
const TONE = { up_to_date: "good", behind: "warning", ahead: "info", not_measured: "nm" };

function gnomonBody(d) {
  const c = d.compare || {};
  const l = d.latest || {};
  return [h("p", { class: "small" }, chip(TONE[c.state] || "neutral", c.state === "behind" ? "alert" : "layers",
    c.state === "not_measured" ? pick("Not measured", "Not measured") : c.said || "", { "data-state": c.state || "" }),
  " ", c.state === "not_measured" ? c.said : null),
  h("p", { class: "small muted", "data-key": "gn-latest" }, l.line || ""),
  c.state === "behind" ? h("p", { class: "small" }, pick("Upgrade it on this machine: ", "Upgrade: "), h("code", null, "gnomon update"),
    pick(", then ", ", then "), h("code", null, "rihmasto doctor"), ".") : null,
  (d.behind || []).length ? h("p", { class: "small", "data-key": "gn-behind" }, pick("Projects that last ran an older Gnomon: ", "Older Gnomon: "),
    d.behind.map((p) => datum(p.title) + " (" + p.ran + ")").join(", "), ".") : null,
  h("p", { class: "small muted" }, pick("For every project on this machine.", "Platform-wide."))];
}

/* The Gnomon row's own part: what is installed, the latest read, and Check now. */
export function gnomonPart() {
  const out = h("div", { class: "gn-latest", "data-control": "gnomon_latest_check" }, h("p", { class: "muted small" }, pick("Reading Gnomon's release…", "Reading…")));
  const show = (d) => fill(out, gnomonBody(d), button(pick("Check now", "Check"), { icon: "refresh", kind: "small", key: "gn-check",
    "data-control": "gnomon_latest_check", onclick: (e) => {
      e.currentTarget.disabled = true;
      api("POST", "/api/gnomon/latest/check", {}).then(show)
        .catch((err) => { if (!(err instanceof AuthError)) fill(out, h("p", { class: "note warning" }, icon("alert"), h("span", null, err.message))); });
    } }));
  api("GET", "/api/gnomon/latest").then(show)
    .catch((e) => { if (!(e instanceof AuthError)) fill(out, h("p", { class: "note warning" }, icon("alert"), h("span", null, e.message))); });
  return out;
}

function reachBody(d) {
  return [h("p", { class: "small", "data-key": "reach-said" }, d.said),
    (d.reached || []).length ? h("p", { class: "small" }, pick("Reaches: ", "Reaches: "), d.reached.map((p) => datum(p.title || p.project)).join(", "), ".") : null,
    (d.kept || []).length ? h("ul", { class: "plain small", "data-key": "reach-kept" }, d.kept.map((k) =>
      h("li", null, icon("folder"), " ", h("b", null, datum(k.title || k.project)), pick(" keeps its own: ", ": "), k.why))) : null];
}

/* "Preview for all projects" on a row a project may differ from: who a change for all projects reaches. */
export function reachButton(surface) {
  if (!REACH.includes(surface)) return null;
  const out = h("div", { class: "sc-reach", "data-surface": surface });
  const b = button(pick("Preview for all projects", "Preview reach"), { icon: "eye", kind: "small quiet", key: "sc-reach:" + surface,
    "data-control": "scope_reach", onclick: () => {
      fill(out, h("p", { class: "muted small" }, pick("Reading which projects it reaches…", "Reading…")));
      api("POST", "/api/scope/reach", { surface }).then((d) => fill(out, reachBody(d)))
        .catch((e) => { if (!(e instanceof AuthError)) fill(out, h("p", { class: "note warning" }, icon("alert"), h("span", null, e.message))); });
    } });
  return h("div", null, b, out);
}
