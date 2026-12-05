/* The area tours' buttons in the walkthrough panel (FR-WLK2, kernel/walkthrough_areas_more.py): each with its map
   control (cockpit/ui_map.json), so Take me there highlights it, and its icon. */

export const AREA_CONTROL = {
  agents: { "data-control": "walk_agents" }, automations: { "data-control": "walk_automations" },
  data: { "data-control": "walk_data" }, health: { "data-control": "walk_health" },
  graph: { "data-control": "walk_graph" }, project: { "data-control": "walk_project" },
  square: { "data-control": "walk_square" },
};

export const AREA_ICON = { agents: "bot", automations: "refresh", data: "server", health: "activity", graph: "graph",
  project: "folder", square: "users" };
