/* Point & Ask: click or highlight any card, finding, failed check, metric, or UI section to ask Rihma
   for a plain-English, AI-grounded explanation, impact assessment, and concrete recommendation.
   100% CSP-safe (no inline styles or scripts). */

import { S, h, icon, say } from "./core.js";
import { openAssistant, send as askRihma } from "./assistant.js";

const PICKABLE = [
  ".as-row", ".ito-row", ".mdl-row", ".heal-card", ".myc-node", ".kpi", ".card", ".panel",
  "article", "tr", "li", "section",
].join(", ");

let active = false;
let hovered = null;
let banner = null;
let btn = null;

function clearHover() {
  if (hovered) {
    hovered.classList.remove("inspect-hover");
    hovered = null;
  }
}

function exitMode() {
  active = false;
  clearHover();
  document.documentElement.classList.remove("inspect-mode");
  if (banner) banner.hidden = true;
  if (btn) btn.setAttribute("aria-pressed", "false");
}

function describeElement(el) {
  const viewTitle = (document.querySelector("#view-title") || {}).textContent || (S.route && (S.route.view || S.route.name)) || "this view";
  const headEl = el.querySelector("h1, h2, h3, h4, b, summary, .card-t");
  const head = headEl ? headEl.textContent.trim().slice(0, 120) : "";
  const raw = (el.textContent || "").replace(/\s+/g, " ").trim().slice(0, 420);
  const idHint = el.dataset && (el.dataset.id || el.dataset.check || el.dataset.set || el.dataset.finding || el.dataset.tile || el.dataset.node || el.dataset.key);
  const label = [head, idHint ? "(" + idHint + ")" : ""].filter(Boolean).join(" ");
  return { viewTitle: viewTitle.trim().slice(0, 80), label, raw };
}

function askAboutText(viewTitle, snippet) {
  openAssistant();
  askRihma("[UI focus · " + viewTitle + "] Explain this in clear context for this project: \""
    + snippet + "\". What is its real impact, is it relevant here, and what decision or next step do you recommend?");
}

/* A chart pointed at (FR-VIZ2): Rihma answers with the chart's own "What it means" line from the server, its place
   and its fix, by rule (kernel/chart_impact.py), instead of reading the chart's text. */
function chartQuestion(el) {
  // the figure's own caption, else the card's (a line chart or heatmap whose line is drawn beside it)
  const cap = [el, el.closest("figure.viz, figure.smx-fig"), el.closest(".card")].filter(Boolean)
    .map((x) => (x.matches("figcaption[data-control='chart_impact']") ? x : x.querySelector("figcaption[data-control='chart_impact']")))
    .find(Boolean);
  if (!cap) return null;
  const said = ((cap.querySelector(":scope > span") || cap).textContent || "").replace(/"/g, "'").trim().slice(0, 380);
  const key = cap.getAttribute("data-impact") || "";
  return "What does this chart mean? " + (key ? "[chart: " + key + "] " : "") + "It says: \"" + said + "\"";
}

function pickTarget(rawTarget) {
  if (!rawTarget || !(rawTarget instanceof Element)) return null;
  if (rawTarget.closest("#inspect-fab, #inspect-banner, #assistant, #assistant-fab")) return null;
  return rawTarget.closest(PICKABLE) || rawTarget;
}

function onMove(e) {
  if (!active) return;
  const hit = pickTarget(e.target);
  if (hit === hovered) return;
  clearHover();
  if (hit) {
    hovered = hit;
    hovered.classList.add("inspect-hover");
  }
}

function onClick(e) {
  if (!active) return;
  const hit = pickTarget(e.target);
  if (!hit) return;
  e.preventDefault();
  e.stopPropagation();
  const chart = hit.closest("figure.viz, figure.smx-fig, figcaption[data-control='chart_impact']") || hit.querySelector("figure.viz") ? chartQuestion(hit) : null;
  exitMode();
  if (chart) { openAssistant(); askRihma(chart); return; }
  const info = describeElement(hit);
  askAboutText(info.viewTitle, info.label ? info.label + " — " + info.raw : info.raw);
}

function onKey(e) {
  if (e.key === "Escape" && active) {
    e.preventDefault();
    exitMode();
    say("Point & Ask cancelled.", "info");
  } else if (e.altKey && (e.key === "i" || e.key === "I") && !e.ctrlKey && !e.metaKey) {
    e.preventDefault();
    toggleInspect();
  }
}

export function toggleInspect() {
  const sel = window.getSelection && String(window.getSelection()).trim();
  if (!active && sel && sel.length >= 3) {
    const viewTitle = ((document.querySelector("#view-title") || {}).textContent || "this view").trim().slice(0, 80);
    askAboutText(viewTitle, sel.slice(0, 420));
    return;
  }
  if (active) {
    exitMode();
    return;
  }
  active = true;
  document.documentElement.classList.add("inspect-mode");
  if (banner) banner.hidden = false;
  if (btn) btn.setAttribute("aria-pressed", "true");
}

export function wireInspectAsk() {
  if (document.getElementById("inspect-fab")) return;
  banner = h("div", { id: "inspect-banner", class: "inspect-bar", role: "status", hidden: true },
    icon("sparkles"),
    h("span", null, "Point & Ask: click any card, finding, failed check, or metric to ask Rihma for context & recommendation."),
    h("button", { type: "button", class: "btn small quiet", onclick: exitMode }, "Cancel (Esc)"));
  btn = h("button", { type: "button", id: "inspect-fab", class: "fab fab-inspect", "aria-pressed": "false",
    "aria-label": "Point and ask Rihma about any element on screen",
    tip: "Point & Ask (Alt+I): click any item or select text to ask Rihma",
    onclick: toggleInspect },
  icon("search"), h("span", { class: "lbl" }, "Point & Ask"));
  document.body.append(banner, btn);
  document.addEventListener("mousemove", onMove, true);
  document.addEventListener("click", onClick, true);
  document.addEventListener("keydown", onKey, true);
}
