/* Try it, per build (FR-SIG1): for the people who test a project, what to test in the build they try (what people
   reported that was fixed in it, by theme), what is known already (so nobody reports it twice), and their own
   reports, each with the loop from report to running. Read from GET /api/projects/{pid}/try/build
   (kernel/signal_try.py). A row opens its drill drawer on the Square's trace; an item to test takes the tester's
   verdict, Works now or Still broken (try_verdict.js, FR-SGA1). 100% CSP-safe (square.css). */

import { S, h, fill, icon, chip, api, enc, plural, AuthError, card } from "./core.js";
import { pick, technical } from "./words.js";
import { openTrace } from "./square_signals.js";
import { verdictButtons, yourVerdict } from "./try_verdict.js";   // a tester's verdict per build (FR-SGA1)

const TONE = { ok: "good", look: "warning", failing: "critical", not_measured: "nm", waiting: "neutral" };
const PLAIN = { reported: "Reported", fix: "Fixed in the code", ci: "Automatic checks", shipped: "In the main version", running: "Running", told: "Said back" };

export function loopChips(steps, cls) {
  return h("ol", { class: cls || "tb-loop", "aria-label": "From report to running" }, (steps || []).map((s) =>
    h("li", null, chip(TONE[s.state] || "neutral", s.state === "ok" ? "check" : s.state === "failing" ? "x-circle" : s.state === "not_measured" ? "dashed" : "clock",
      technical() ? s.label : (PLAIN[s.id] || s.label), { tip: technical() ? s.said : (s.plain || s.said) }))));
}

function item(pid, r, extra) {
  return h("li", { class: "tb-item" },
    h("button", { type: "button", class: "linklike", "data-control": "signal_trace", "data-key": "tb:" + r.ref, onclick: () => openTrace(pid, r.ref, () => {}) },
      h("span", { "data-ud": "" }, r.text)),
    h("p", { class: "small muted" }, (r.area ? r.area + " · " : "") + (r.at ? String(r.at).slice(0, 10) : "no date")), extra || null);
}

export function tryBuildPanel(pid) {
  const box = h("div", { class: "tb", "data-control": "try_build" }, h("p", { class: "muted" }, "Reading what to test in this build…"));
  const paint = (build) => api("GET", "/api/projects/" + enc(pid) + "/try/build?person=" + encodeURIComponent((S.person || "").trim())
    + (build ? "&build=" + encodeURIComponent(build) : "")).then((d) => {
    const pickBuild = d.builds.length > 1 ? h("select", { "aria-label": "The build you try", "data-key": "tb-build" },
      d.builds.map((b) => h("option", { value: b.id, selected: b.id === d.build.id }, b.label))) : null;
    if (pickBuild) pickBuild.addEventListener("change", () => paint(pickBuild.value));
    const window = d.build.since_said ? " (" + d.build.since_said + ")" : "";
    fill(box,
      h("div", { class: "tb-head" }, h("b", null, d.build.label), pickBuild,
        h("span", { class: "muted small" }, plural(d.voices, "report") + " from people collected for this project"
          + (d.confirmed || d.reopened ? " · in this build " + d.confirmed + " confirmed, " + d.reopened + " still broken" : ""))),
      card({ title: pick("Test this in this build", "Fixed in this build: test it"), icon: "check-circle", id: "tb-test",
        info: "What people reported that was fixed in this build" + window + ". Try each: if it is still wrong, report it again." },
      d.test_count ? h("div", null, d.test_this.map((g) => h("div", null, h("h4", { class: "small" }, g.theme),
        h("ul", { class: "plain tb-list" }, g.items.map((r) => item(pid, r, verdictButtons(pid, d.build, r, () => paint(d.build.id))))))))
        : h("p", { class: "muted small" }, d.voices ? "Nothing people reported was fixed in this build" + window + "."
          : "No report from people is collected for this project yet: the Square shows where its users talk and collects it.",
        d.voices ? null : h("a", { href: "#/square?project=" + enc(pid), "data-key": "tb-square" }, " Open the Square"))),
      card({ title: pick("Known already", "Known open reports"), icon: "eye", id: "tb-known",
        info: "What people reported that is still open, newest first: no need to report it again." },
      d.known.length ? h("ul", { class: "plain tb-list" }, d.known.map((r) => item(pid, r)))
        : h("p", { class: "muted small" }, "Nothing open is known."),
      d.known_total > d.known.length ? h("p", { class: "small muted" }, (d.known_total - d.known.length) + " more on the Square.") : null),
      card({ title: "Your reports", icon: "user", id: "tb-yours", info: "The reports you filed here, each from report to running." },
        !S.person ? h("p", { class: "muted small" }, "Say who you are (the person chip) to see your own reports.")
          : d.yours.length ? h("ul", { class: "plain tb-list" }, d.yours.map((r) => item(pid, r, h("div", null, yourVerdict(r), loopChips(r.loop)))))
            : h("p", { class: "muted small" }, "You have not reported anything here yet: Report what you saw, on any check below.")));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "note warning" }, icon("alert"), " " + e.message)); });
  paint(null);
  return box;
}
