/* Card priority, size, epic details and linked pull requests on the organic board (FR-STA1-AC-19, AC-21).
   Helpers mounted in organicboard.js; classes only, no inline styles. */

import { h, chip } from "./core.js";

const PRIO_TONE = { 0: "critical", 1: "warning", 2: "info", 3: "neutral" };
const PR_TONE = { open: "accent", draft: "neutral", merged: "good", closed: "neutral" };

function safeUrl(url) {
  const s = String(url || "").trim();
  return /^https?:\/\//i.test(s) ? s : null;
}

export function priorityChips(c) {
  const out = [];
  if (c.priority) out.push(chip(PRIO_TONE[c.rank] || "neutral", "flag", c.priority, { "data-priority": c.priority }));
  if (c.size) out.push(chip("neutral", null, c.size, { "data-size": c.size }));
  return out;
}

export function prChips(c) {
  return (c.prs || []).slice(0, 2).map((pr) => chip(
    PR_TONE[pr.state] || "neutral", "merge", "#" + pr.number + " " + (pr.state || "open"),
    { "data-control": "board_prs", "data-key": "ob-pr:" + pr.number },
  ));
}

export function epicHead(b, g) {
  if (b.by !== "epic") return null;
  const ep = (b.epic_list || []).find((e) => e.id === g.key || String(e.id || "").toUpperCase() === String(g.key || "").toUpperCase());
  if (!ep) return null;
  return h("span", { class: "ob-epic-meta", "data-epic-meta": ep.id },
    ep.title ? h("span", null, ep.title) : null,
    ep.stage ? chip("accent", null, ep.stage) : null,
    ep.owner ? chip("info", "user", ep.owner) : null);
}

export function factSummary(c) {
  const parts = [];
  if (c.priority) parts.push(" Priority: " + c.priority + ".");
  if (c.size) parts.push(" Size: " + c.size + ".");
  if (c.epic && (c.epic_title || c.epic_stage)) {
    parts.push(" Epic " + c.epic + ": " + (c.epic_title || "") + (c.epic_stage ? " (" + c.epic_stage + ")" : "") + ".");
  }
  return parts.join("");
}

export function prSteps(c) {
  return (c.prs || []).map((pr) => ({
    icon: "merge",
    text: "PR #" + pr.number + " (" + (pr.state || "open") + "): " + (pr.title || pr.branch || ""),
    href: safeUrl(pr.url),
    tone: PR_TONE[pr.state] || "neutral",
  }));
}
