/* Rihmasto itself (_factory) has three views: Overview, Inbox and Ledger (FACTORY_VIEWS). A link to any other of its
   views used to show its Overview silently, so every tab read the same (FR-SWO1, FB-0014). Now the page says which
   view does not apply to Rihmasto itself and where its platform-wide equivalent is: the page of the same area across
   every project (``<view>_all``), else the one that holds it. CSP-safe. */

import { h, icon, PAGES, PAGE_ROUTES, VIEWS } from "./core.js";

// A project view whose platform page has another name (none of these has a "<view>_all").
const ELSEWHERE = { board: "projects", checks: "health_all", context: "data_all", itdata: "connections", triage: "decide",
  swarm: "agents_all", agent_sessions: "agents_all", aitools: "agents_all", enforcement: "govern_all", evidence: "govern_all",
  itops: "govern_all", gnomon_posture: "govern_all", releases: "govern_all", destinations: "connections" };

export function platformPage(view) {
  const page = PAGE_ROUTES[view + "_all"] ? view + "_all" : ELSEWHERE[view];
  return page && PAGES[page] ? { page, route: PAGE_ROUTES[page], label: PAGES[page].label } : null;
}

/* The note on top of Rihmasto itself when the route asked for a view it does not have; null when it has it. */
export function factoryViewNote(asked, shown) {
  if (!asked || asked === shown || !VIEWS[asked]) return null;
  const where = platformPage(asked);
  return h("p", { class: "callout", role: "note", "data-panel": "factory-view" }, icon("info"),
    h("span", null, (VIEWS[asked].label || asked) + " is a project's view: Rihmasto itself has Overview, Inbox and Ledger. "),
    where ? h("a", { class: "callout-go", href: where.route, "data-key": "factory-view-go" }, "Open " + where.label + " for every project")
      : h("span", { class: "muted" }, "Open a project to see it."));
}
