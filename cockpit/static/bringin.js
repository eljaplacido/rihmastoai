/* Bring someone in: unified People-in-the-loop sharing modal from any project header.
   Offers three effortless paths — temporary read-only demo/observer link (localhost or Tailscale),
   role-scoped reviewer ask (HITL /r/), and lasting team collaboration (Settings -> People). */

import { S, h, fill, icon, button, api, act, say, signed, needPerson, openModal, closeModal, link, VIEWS } from "./core.js";
import { followNow } from "./observe_follow.js";

const DURATIONS = [[1, "1 hour"], [24, "1 day"], [168, "1 week"]];

function copyUrl(url) {
  const fallback = () => say("Select and copy: " + url, "warning");
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(url).then(() => say("Link copied. Share it yourself.", "good"), fallback);
  } else fallback();
}

function quickObserver(p) {
  const pid = p.meta.id;
  const curView = (S.route && S.route.name === "project" && S.route.view) || "overview";
  const curLabel = (VIEWS[curView] && VIEWS[curView].label) || curView;
  let hours = 24;
  const guest = h("input", { id: "bi-guest", type: "text", maxlength: "80", placeholder: "Guest or teammate name (optional)", autocomplete: "off" });
  const seg = h("div", { class: "seg", role: "radiogroup", "aria-label": "Duration" });
  const drawSeg = () => fill(seg, DURATIONS.map(([v, lbl]) => h("button", { type: "button", role: "radio", class: "seg-b",
    "aria-checked": String(v === hours), onclick: () => { hours = v; drawSeg(); } }, h("span", { class: "lbl" }, lbl))));
  drawSeg();
  const out = h("div", { class: "bi-out" });
  const make = button("Create temporary read-only link", { icon: "link", kind: "primary small", key: "bi-make" });
  make.addEventListener("click", () => {
    if (!needPerson()) return;
    act(make.parentElement, async () => {
      const body = Object.assign({ scope: "project", project: pid, hours, guest: guest.value.trim(), confidential: !!p.meta.confidential }, signed());
      const made = await api("POST", "/api/observe/links", body);
      await api("POST", "/api/observe/presence", Object.assign({ project: pid, view: curView }, signed())).catch(() => {});
      followNow();
      fill(out, h("div", { class: "note good", role: "status" }, icon("check-circle"),
        h("div", null, h("p", null, h("b", null, "Shown once: "), made.said || "Temporary observer link created."),
          h("p", { class: "mono small" }, made.url),
          h("div", { class: "btns" },
            button("Copy link", { icon: "copy", kind: "small primary", onclick: () => copyUrl(made.url) }),
            h("a", { class: "btn small", href: made.url, target: "_blank", rel: "noopener noreferrer" }, icon("external"), h("span", { class: "lbl" }, "Open guest preview"))),
          h("p", { class: "small muted" }, "Opens directly on ", h("b", null, curLabel), " and follows your view live (Live map, Board, Knowledge graph, Destinations, Overview, Channel). For another machine, serve behind Tailscale (--public-origin https://...) or a restricted SSH tunnel."))));
    });
  });
  return h("section", { class: "panel", "aria-labelledby": "bi-obs-h" },
    h("h3", { id: "bi-obs-h" }, icon("eye"), " 1. Share this live view (read-only)"),
    h("p", { class: "small muted" }, "Opens on ", h("b", null, curLabel), " with the real interactive Live map, Board, Knowledge graph, Destinations, and Overview — read-only, time-limited, and revocable any time."),
    h("div", { class: "field" }, h("label", { for: "bi-guest" }, "Who is viewing?"), guest),
    h("div", { class: "field" }, h("label", null, "Expires after"), seg),
    h("div", { class: "btns" }, make, h("a", { class: "btn small quiet", href: "#/share", onclick: () => closeModal() }, "Manage all observer links")),
    out);
}

function modalBody(p) {
  const pid = p.meta.id;
  return h("div", { class: "myc-view" },
    quickObserver(p),
    h("section", { class: "panel", "aria-labelledby": "bi-hitl-h" },
      h("h3", { id: "bi-hitl-h" }, icon("users"), " 2. Ask a specific person or role to review / decide"),
      h("p", { class: "small muted" }, "Send a scoped one-use review link (/r/) to a legal, security, business, or end-user reviewer — their signed answer lands straight in the project ledger."),
      h("div", { class: "btns" },
        h("a", { class: "btn small primary", href: link(pid, "loop"), onclick: () => closeModal() }, icon("users"), h("span", { class: "lbl" }, "Open People in the loop")),
        h("a", { class: "btn small", href: link(pid, "try"), onclick: () => closeModal() }, icon("play"), h("span", { class: "lbl" }, "Open Try-it checklist")))),
    h("section", { class: "panel", "aria-labelledby": "bi-team-h" },
      h("h3", { id: "bi-team-h" }, icon("shield"), " 3. Grant lasting role-based access (Team or Tailscale)"),
      h("p", { class: "small muted" }, "Add persistent collaborators with role grants (Developer, IT, Product owner, Compliance) or connect another developer over Tailscale."),
      h("div", { class: "btns" },
        h("a", { class: "btn small", href: "#/settings", onclick: () => closeModal() }, icon("settings"), h("span", { class: "lbl" }, "Open Settings · People")))));
}

export function bringInButton(p) {
  return button("Bring someone in", { icon: "users", kind: "small quiet", key: "ph-bring-in",
    "data-control": "bring_in", tip: "Share a demo, ask a reviewer in any role, or add a teammate",
    onclick: () => openModal("Bring someone into " + (p.meta.title || p.meta.id), modalBody(p), { icon: "users", wide: true }) });
}
