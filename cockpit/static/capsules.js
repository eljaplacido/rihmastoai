/* Capsules: a project's views grouped by purpose (D-0024, FR-UXO1). Five capsules (Now, Build, Run, Govern,
   Agents) are the top row of tabs; each opens its own short row of views. A view takes part by REGISTERING:

     registerView({ id: "sessions", capsule: "agents", label: "Sessions", icon: "bot",
                    personas: ["developer", "it"], order: 20, render: (p, inbox, ctx) => node,
                    when: (p, ctx) => true, wait: (p, inbox) => 0 });

   `id` is the view's address (#/p/<pid>/<id>; add it to core.js PAGE_ROUTES and cockpit/ui_map.json), `render`
   draws it (or `module` names a module under /static/ whose `render` export does, imported when first opened),
   `when` says whether it applies to this project, `wait` how many things in it wait on the person (the capsule's
   badge). `personas` brings the view forward for them (it comes first in its capsule); every view stays
   reachable for every persona. A view that is not registered simply does not appear.

   The person may hide views they never use and pin a favourite to the top row (Customize, per person); a view
   that holds a decision waiting on them is never hidden. Addresses stay #/p/<pid>/<view>, so every old link
   still opens the right capsule and view. */

import { S, h, icon, local, VIEWS, PAGE_ROUTES, PROJECT_VIEWS, FACTORY_VIEWS, enc, plural } from "./core.js";
import { word, viewWord } from "./words.js";
import { tabChoices, saveTabChoices } from "./layoutstore.js";
import { agentSessionsFor } from "./agentobs.js";

export const CAPSULES = [
  { id: "now", label: "Now", icon: "bell" },
  { id: "build", label: "Build", icon: "hammer" },
  { id: "run", label: "Run", icon: "server" },
  { id: "govern", label: "Govern", icon: "shield" },
  { id: "agents", label: "Agents", icon: "bot" },
];
// The capsule each persona opens a project in.
export const PERSONA_CAPSULE = {
  business_owner: "now", product_owner: "now", stakeholder: "now", concept_evaluator: "now", end_user: "now",
  developer: "build", it: "run", operations: "run", compliance: "govern",
  ai_architect: "agents",   // the AI architect opens a project in Agents, on Agent operations (FR-AOP1)
};

const REG = new Map();

/* Register a view into a capsule. Calling it again for the same id replaces the entry (a module may refine the
   built-in one). The view's label and icon are added to VIEWS and its address to the routes when missing. */
export function registerView(v) {
  if (!v || !v.id || !CAPSULES.some((c) => c.id === v.capsule)) throw new Error("registerView: an id and a known capsule are needed");
  const prev = REG.get(v.id) || {};
  const entry = Object.assign({ order: 50, personas: [] }, prev, v);
  REG.set(v.id, entry);
  if (!VIEWS[v.id]) VIEWS[v.id] = { label: entry.label || v.id, icon: entry.icon || "layers" };
  if (!PAGE_ROUTES[v.id]) PAGE_ROUTES[v.id] = "#/p/{pid}/" + v.id;
  if (!PROJECT_VIEWS.includes(v.id)) PROJECT_VIEWS.push(v.id);
  return entry;
}
export function registered(id) { return REG.get(id) || null; }
export function capsuleOf(id) { const r = REG.get(id); return r ? r.capsule : "now"; }
// A view's label in the reader's words (words.js): "Decision record" for a business owner, "Ledger" for a developer.
export function labelOf(id) { const r = REG.get(id); return viewWord(id, (r && r.label) || (VIEWS[id] || {}).label || id); }

const adoptedOrAttached = (p) => ["adopted", "attached"].includes(p.meta.source_kind);
// The views Rihmasto has today. Other streams register theirs (Sessions, Context, Knowledge graph) the same way.
[
  ["overview", "now", 10, ["business_owner", "product_owner", "stakeholder"]],
  ["inbox", "now", 20],
  ["review", "now", 30],
  ["questions", "now", 40, ["concept_evaluator", "business_owner"]],
  ["plan", "now", 15, [], (p, ctx) => !!(ctx && (ctx.planOpen || ctx.current === "plan"))],
  ["spec", "build", 10],
  ["graph", "build", 15],          // how the spec, contract, tests, decisions and agents connect (graph.js, FR-GRV1)
  ["tasks", "build", 20, ["developer"]],
  ["changes", "build", 30],
  ["align", "build", 40, [], adoptedOrAttached],
  ["console", "build", 50],
  ["assumptions", "build", 60],
  ["assessment", "build", 70, [], (p) => p.meta.source_kind === "adopted"],
  ["cell", "build", 80],
  ["destinations", "run", 5],      // where the capability goes, and publishing (destinations.js, FR-DST1)
  ["releases", "run", 10, ["it"]],
  ["outputs", "run", 20],
  ["checks", "run", 30, ["operations"]],
  ["automations", "run", 40],
  ["try", "run", 50, ["end_user"]],
  ["incidents", "run", 60, ["operations"]],   // what went wrong here, remedies and fixes (heal.js, FR-HEAL1)
  ["evidence", "govern", 10, ["compliance"]],
  ["track", "govern", 20],
  ["insights", "govern", 30],
  ["ledger", "govern", 50],
  ["agents", "agents", 10],
  ["context", "agents", 20],
  ["agent_sessions", "agents", 25, ["developer", "it"], () => agentSessionsFor()],   // opt-in (agentobs.js, FR-OBS1)       // what each agent is given, and the context's health (context.js, FR-CTX1)
  ["aitools", "agents", 30],       // every project: a built one's says it has no repository AI-tool setup
].forEach(([id, capsule, order, personas, when]) => registerView({ id, capsule, order, personas: personas || [], when: when || null }));
// The development board with the developer briefing, and the trace of every interaction (devboard.js, devtrace.js, FR-DEV1).
registerView({ id: "board", capsule: "build", order: 5, personas: ["developer"], label: "Board", icon: "pipeline", module: "devboard.js" });
registerView({ id: "trace", capsule: "agents", order: 15, personas: ["developer"], label: "Trace", icon: "timeline", module: "devtrace.js" });
// IT's view of what the project connects to, its data flow and credentials (itdata.js, FR-ITD1)
registerView({ id: "itdata", capsule: "run", order: 7, personas: ["it"], module: "itdata.js", label: "Integrations and data", icon: "plug" });
// What IT checks here and why, by solution type, eval sets and any assessment (itops.js, FR-ITO1)
registerView({ id: "itops", capsule: "run", order: 8, personas: ["it", "operations"], module: "itops.js", label: "IT checks", icon: "pulse" });
// How well Gnomon governs the project and what to tighten first, from its own Gnomon files (gnomon_posture.js, FR-GNP1)
registerView({ id: "gnomon_posture", capsule: "govern", order: 20, personas: ["developer", "it"], module: "gnomon_posture.js", label: "Gnomon safety", icon: "shield" });
// How strict each stage is: levels per environment, the pipeline beside them (enforcement.js, FR-ENF1)
registerView({ id: "enforcement", capsule: "govern", order: 15, label: "Enforcement", icon: "shield", personas: ["compliance", "it"], module: "enforcement.js" });
// Rihmasto's own words by team and by project, the project's team, and what applies where (vocab.js, FR-TM2)
registerView({ id: "vocabulary", capsule: "govern", order: 18, label: "Vocabulary", icon: "book", personas: ["it"], module: "vocab.js" });
// People in the loop: who still has to answer, people outside, advise or require (hitl.js, FR-HITL1)
registerView({ id: "loop", capsule: "govern", order: 17, label: "People in the loop", icon: "users",
  personas: ["compliance", "business_owner", "product_owner"], module: "hitl.js",
  wait: (p) => ((p.now || {}).hitl || []).length });   // required answers that hold delivery (FR-HITL2)
REG.get("agents").label = "Channel";
REG.get("checks").label = "Health";
REG.get("aitools").label = "AI tools";
REG.get("aitools").icon = "sparkles";
// Never lost, who acted and decision triage (FR-NVL1): the blocking few and the rest assumed; who did each run.
registerView({ id: "triage", capsule: "now", order: 22, label: "Decide what matters", icon: "list", module: "triage.js" });
registerView({ id: "who", capsule: "agents", order: 40, label: "Who acted", icon: "bot", module: "whoacted.js" });
// Agent operations (agentops.js, FR-AOP1): what each agent role costs, how fast it is and what it is given.
registerView({ id: "agentops", capsule: "agents", order: 5, personas: ["ai_architect"], label: "Agent operations",
  icon: "gauge", module: "agentops.js" });
// Organic three-layer live mycelium map (mycelium.js): dev/IDE soil <-> Rihmasto core <-> deploy canopy.
registerView({ id: "map", capsule: "agents", order: 7, personas: ["developer", "operations", "business_owner"],
  label: "Live map", icon: "graph", module: "mycelium.js" });
// The agent swarm (swarm.js, FR-SWM1): every agent as a lane, nudge any of them, see it arrive. The Agents capsule's first view,
// after Agent operations for the AI architect (FR-AOP1).
registerView({ id: "swarm", capsule: "agents", order: 6, personas: ["developer", "ai_architect", "it", "operations", "business_owner", "product_owner"],
  label: "Swarm", icon: "bot", module: "swarm.js" });
// Each build area registers its views in its own block, as the lines above.
// >>> dev: development as it happens (FR-DEV3, FR-DEV4, FR-OBS2)
// Development now (devlive.js, FR-DEV3): who works on what, where, now, on every machine; the live map moves to 8 (C11).
registerView({ id: "devlive", capsule: "agents", order: 7, personas: ["developer", "it", "ai_architect", "operations", "business_owner", "product_owner"],
  label: "Development now", icon: "activity", module: "devlive.js" });
registerView({ id: "map", capsule: "agents", order: 8 });
// <<< dev

// >>> cld: cloud and remote agents' outputs (FR-CLD1, FR-CLD2)
// Cloud and remote agents (cloud_agents.js): their pull requests, CI and pushes, and what waits on you.
registerView({ id: "cloud", capsule: "agents", order: 9, personas: ["developer", "ai_architect", "it", "operations", "product_owner", "business_owner"],
  label: "Cloud agents", icon: "cloud", module: "cloud_agents.js" });
// <<< cld

// >>> rev: agent reviews and the brief's test command (FR-ARV1, FR-ARV2, FR-BTC1)
// Agent reviews and audits (agentreviews.js, FR-ARV1, FR-ARV2): handed to an agent, findings back, each decided.
// In Build after Changes (order 30), which its findings feed (plan C11). It leads the capsule only for compliance,
// whose audits these are: a persona named here puts the view first (inCapsule), above the spec and the Board.
registerView({ id: "agent_reviews", capsule: "build", order: 32, label: "Agent reviews", icon: "search",
  personas: ["compliance"], module: "agentreviews.js" });
// <<< rev

// >>> smc: stage 8, model versions and the causal layer (FR-STG8, FR-MLO1, FR-CAU1)
// Maintain (maintain.js): a project in service, stage 8; shown from stage 7, when a release runs in production.
registerView({ id: "maintain", capsule: "run", order: 12, personas: ["operations"], label: "Maintain", icon: "refresh",
  module: "maintain.js", when: (p) => Number(p.meta.stage || 0) >= 7 });
// Model versions (model_versions.js): an ML project's register, promotion, rollback and drift.
registerView({ id: "model_versions", capsule: "run", order: 11, personas: [], label: "Model versions", icon: "brain",
  module: "model_versions.js", when: (p) => ["ml_pipeline", "ml_experiment"].includes(p.meta.profile) });
// <<< smc

// Focused view sets per lens: optional role-based tab filter so users can declutter without losing any view.
const LENS_FOCUS = {
  business: ["overview", "inbox", "triage", "review", "spec", "changes", "destinations", "outputs", "track", "loop", "map", "swarm", "agents"],
  concept: ["overview", "inbox", "questions", "plan", "spec", "assumptions", "changes", "align", "destinations", "try", "loop", "evidence", "map", "swarm", "agents"],
  delivery: ["overview", "inbox", "review", "board", "tasks", "spec", "console", "align", "destinations", "checks", "releases", "gnomon_posture", "track", "map", "swarm", "trace", "agents", "aitools"],
  operations: ["overview", "inbox", "board", "console", "destinations", "releases", "checks", "itops", "itdata", "incidents", "enforcement", "gnomon_posture", "map", "swarm", "trace", "agents"],
  compliance: ["overview", "inbox", "triage", "spec", "assessment", "destinations", "releases", "checks", "evidence", "enforcement", "loop", "ledger", "map", "swarm", "who"],
  insight: ["overview", "inbox", "review", "board", "graph", "destinations", "checks", "insights", "track", "map", "swarm", "agentops", "trace", "context", "agents"],
};
// >>> epics-roles-devbrief: the role views (FR-ROL1)
// Priorities: what to do first per persona, an Eisenhower matrix (matrix.js); Product: goals, epics and requirements
// rolled up, the product owner's own view (productview.js), where a product owner lands (kernel/lenses.py PERSONA_VIEW).
registerView({ id: "priorities", capsule: "now", order: 21, label: "Priorities", icon: "list", module: "matrix.js" });
registerView({ id: "product", capsule: "now", order: 12, personas: ["product_owner"], label: "Product", icon: "flag", module: "productview.js" });
registerView({ id: "overview", capsule: "now", personas: ["business_owner", "stakeholder"] });   // the product owner opens on Product
LENS_FOCUS.business.push("priorities", "product");
LENS_FOCUS.concept.push("priorities", "product");
["delivery", "operations", "compliance"].forEach((l) => LENS_FOCUS[l].push("priorities"));
LENS_FOCUS.insight.push("product");
// <<< epics-roles-devbrief
// Each build area adds its views to a lens in its own block: LENS_FOCUS.delivery.push("<view>").
// >>> cld: cloud and remote agents' outputs (FR-CLD1, FR-CLD2)
LENS_FOCUS.delivery.push("cloud");
LENS_FOCUS.operations.push("cloud");
LENS_FOCUS.insight.push("cloud");
// <<< cld

// >>> rev: agent reviews and the brief's test command (FR-ARV1, FR-ARV2, FR-BTC1)
LENS_FOCUS.business.push("agent_reviews");
LENS_FOCUS.delivery.push("agent_reviews");
LENS_FOCUS.compliance.push("agent_reviews");
LENS_FOCUS.insight.push("agent_reviews");
// <<< rev

// >>> smc: stage 8, model versions and the causal layer (FR-STG8, FR-MLO1)
LENS_FOCUS.operations.push("maintain", "model_versions");
LENS_FOCUS.delivery.push("model_versions");
LENS_FOCUS.business.push("maintain");
// <<< smc
function lensFocusOn() { return local.get("gf.tabFocus") === "1"; }
function setLensFocus(on) { local.set("gf.tabFocus", on ? "1" : "0"); }

// -- the person's choices: hidden views and pinned ones, per person ----------------------------------------

// Kept on the server per person with the view layouts (layoutstore.js), so they follow the person to any computer.
export function tabPrefs() { return tabChoices(); }
export function setTabPrefs(prefs) { saveTabChoices({ hidden: prefs.hidden || [], pinned: prefs.pinned || [] }); }
export function toggleTab(kind, id) {
  const p = tabPrefs();
  const list = p[kind];
  const i = list.indexOf(id);
  if (i >= 0) list.splice(i, 1); else list.push(id);
  setTabPrefs(p);
  return p;
}
export function resetTabs() { setTabPrefs({ hidden: [], pinned: [] }); }

// -- which views a project has, by capsule -----------------------------------------------------------------

/* The registered views that apply to this project and whose module is on (``viewOn``), in their capsule's order,
   the persona's own views first. The factory's own canon has only its three views. */
export function availableViews(p, ctx, viewOn) {
  if (p.meta.factory) return FACTORY_VIEWS.slice();
  return [...REG.values()].filter((r) => (!r.when || r.when(p, ctx)) && viewOn(r.id, p.meta.id) && (r.render || r.module || ctx.builtIn(r.id)))
    .map((r) => r.id);
}
export function inCapsule(cap, views) {
  const forMe = (id) => ((REG.get(id) || {}).personas || []).includes(S.persona);
  return views.filter((v) => capsuleOf(v) === cap)
    .sort((a, b) => Number(forMe(b)) - Number(forMe(a)) || (REG.get(a) || {}).order - (REG.get(b) || {}).order);
}
function lastKey(pid, cap) { return "gf.cap." + pid + "." + cap; }
export function rememberView(pid, view) { local.set(lastKey(pid, capsuleOf(view)), view); }
/* The view a capsule opens on: the one last opened there, else its first view the person has not hidden. */
export function capsuleHome(pid, cap, views) {
  const list = inCapsule(cap, views);
  const last = local.get(lastKey(pid, cap));
  if (last && list.includes(last)) return last;
  const hidden = tabPrefs().hidden;
  return list.find((v) => !hidden.includes(v)) || list[0] || null;
}
export function defaultView(pid, views) {
  const cap = PERSONA_CAPSULE[S.persona] || "now";
  return capsuleHome(pid, cap, views) || capsuleHome(pid, "now", views) || views[0];
}

// What waits on the person in each capsule: the Inbox's cards (Now) and what a registered view counts.
const CARD_CAPSULE = { change: "build", escalation: "build", deploy_gate: "run", incident: "run", road: "run", trust: "run",
  runner: "run", update: "run", holdout_ruling: "govern" };
export function capsuleWaits(p, inbox, views) {
  const out = { now: 0, build: 0, run: 0, govern: 0, agents: 0 };
  const cards = (inbox && inbox.cards) || [];
  out.now = cards.length;
  cards.forEach((c) => { const cap = CARD_CAPSULE[c.kind]; if (cap) out[cap] += 1; });
  views.forEach((v) => { const r = REG.get(v); if (r && r.wait) { try { out[r.capsule] += Number(r.wait(p, inbox)) || 0; } catch (e) { /* a count it cannot read */ } } });
  return out;
}

// -- drawing ---------------------------------------------------------------------------------------------

/* The capsule row and the current capsule's views. While the person customizes (S.customizingView), each view
   carries Hide and Pin. A hidden view that holds a decision waiting on them stays, marked. */
export function capsuleNav(pid, views, current, waits, opts) {
  const o = opts || {};
  const prefs = tabPrefs();
  const curCap = capsuleOf(current);
  const href = (v) => "#/p/" + enc(pid) + "/" + v;
  const waitsIn = (v) => (v === "inbox" ? (waits.now || 0) : 0);
  const top = CAPSULES.filter((c) => inCapsule(c.id, views).length).map((c) => {
    const on = c.id === curCap;
    const n = waits[c.id] || 0;
    const tip = word("capsule." + c.id) + (n ? " · " + plural(n, "thing") + " waiting on you" : "");
    return h("li", null, h("a", { class: "cap-t" + (on ? " on" : ""), href: href(capsuleHome(pid, c.id, views)), "data-capsule": c.id,
      "aria-current": on ? "true" : null, tip, "data-control": "capsules" },
    icon(c.icon), h("span", { class: "lbl" }, c.label),
    n ? h("span", { class: "count", "aria-label": plural(n, "thing") + " waiting on you" }, String(n)) : null));
  });
  const pins = prefs.pinned.filter((v) => views.includes(v) && capsuleOf(v) !== curCap).map((v) => h("li", null,
    h("a", { class: "cap-t pin", href: href(v), "data-pin": v, tip: "Pinned: " + labelOf(v) }, icon((VIEWS[v] || {}).icon || "layers"),
      h("span", { class: "lbl" }, labelOf(v)))));
  const allInCap = inCapsule(curCap, views);
  const focusSet = LENS_FOCUS[S.lens || "business"] || null;
  const focused = !o.customizing && lensFocusOn() && !!focusSet;
  const isKept = (v) => v === current || waitsIn(v) || prefs.pinned.includes(v) || !focused || focusSet.includes(v);
  const sub = allInCap.filter((v) => (o.customizing || v === current || !prefs.hidden.includes(v) || waitsIn(v)) && isKept(v));
  const hiddenCount = allInCap.filter((v) => prefs.hidden.includes(v) && v !== current && !waitsIn(v)).length;
  const filteredOut = focusSet ? allInCap.filter((v) => !prefs.hidden.includes(v) && v !== current && !waitsIn(v) && !prefs.pinned.includes(v) && !focusSet.includes(v)).length : 0;
  const capLabel = (CAPSULES.find((c) => c.id === curCap) || {}).label || "";
  const lensLabel = (((S.meta && S.meta.lenses) || {})[S.lens] || {}).label || S.lens || "role";
  const focusBtn = !o.customizing && filteredOut > 0 ? h("li", { class: "tab-focus-btn" },
    h("button", { type: "button", class: "btn tiny quiet", "data-control": "tab_focus", "data-key": "tab-focus",
      "aria-pressed": String(focused), onclick: () => { setLensFocus(!focused); if (o.onChange) o.onChange(); } },
      icon("filter"), h("span", { class: "lbl" }, focused ? "Show all (+" + filteredOut + ")" : "Focus for " + lensLabel))) : null;
  return h("nav", { class: "caps" + (o.customizing ? " cz-tabs" : ""), "aria-label": "Project areas" },
    h("ul", { class: "caps-top", role: "list" }, top, pins),
    h("ul", { class: "tabs caps-sub", role: "list", "aria-label": capLabel + " views" }, sub.map((v) => {
      const on = v === current;
      const hidden = prefs.hidden.includes(v);
      const pinned = prefs.pinned.includes(v);
      return h("li", { class: hidden ? "is-hidden" : null },
        h("a", { href: href(v), "aria-current": on ? "page" : null, class: on ? "on" : null, "data-view": v },
          icon((VIEWS[v] || {}).icon || "layers"), h("span", null, labelOf(v)),
          waitsIn(v) ? h("span", { class: "count", "aria-label": plural(waitsIn(v), "card") + " waiting on you" }, String(waitsIn(v))) : null,
          v === "plan" && o.planOpen ? h("span", { class: "tab-wait", tip: "Waits on approval" }, icon("user")) : null),
        o.customizing ? h("span", { class: "tab-cz" },
          h("button", { type: "button", class: "icon-btn tiny", "data-control": "customize_tabs", "data-key": "tabhide:" + v,
            "aria-pressed": String(hidden), "aria-label": (hidden ? "Show " : "Hide ") + labelOf(v), tip: hidden ? "Show this tab" : "Hide this tab",
            disabled: (waitsIn(v) && !hidden) || null, onclick: () => { toggleTab("hidden", v); if (o.onChange) o.onChange(); } }, icon(hidden ? "eye" : "x")),
          h("button", { type: "button", class: "icon-btn tiny", "data-key": "tabpin:" + v, "aria-pressed": String(pinned),
            "aria-label": (pinned ? "Unpin " : "Pin ") + labelOf(v) + " to the top row", tip: pinned ? "Unpin from the top row" : "Pin to the top row",
            onclick: () => { toggleTab("pinned", v); if (o.onChange) o.onChange(); } }, icon(pinned ? "check" : "flag"))) : null);
    }),
    hiddenCount && !o.customizing ? h("li", { class: "tabs-hidden muted small" }, plural(hiddenCount, "tab") + " hidden") : null,
    focusBtn));
}
