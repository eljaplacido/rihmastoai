/* The play-test map (FR-INS2, FB-0022; kernel/insights_playtest.py): for a game, which parts to play-test now and
   why; for any other project, what changed to try. Read from GET /api/projects/<pid>/playtest:

     - the build under test: its revision and whether its tests are green on Health;
     - one row per part (the file that states its behaviours), what to test first on top: changed since it was last
       played and with open issues, then changed, then never played. Columns: behaviours (with how many name a test),
       changed since played, open issues, last play-test. A row opens the drill drawer: the behaviours to check in
       play, the open issues with their file and line, the last verdict, and Record a play-test;
     - the issues not tied to a part, the Try it checks not proven yet, and what people reported (the Delivery
       square's area, when it is there).

   Recording a verdict (POST, signed) keeps it in the project's ledger; nothing is written into the project's folder.
   With no source mapped it says so and shows where to map one. Classes only (insights.css). */

import { h, fill, icon, api, say, button, chip, enc, needPerson, signed, AuthError, openModal, closeModal, plural } from "./core.js";
import { openDrawer } from "./tracedrawer.js";
import { meter } from "./charts.js";
import { ask } from "./nowshould.js";
import { issueDialog, reportButton, reportedChip, reportedList } from "./playtest_issue.js";   // FR-INS2-AC-10

const VERDICTS = [["passed", "Passed in play", "check-circle"], ["failed", "Failed in play", "x-circle"],
  ["could_not_check", "Could not check", "dashed"]];
const STATE = { test: ["warning", "alert", "test now"], never: ["gap", "dashed", "never played"], ok: ["good", "check-circle", "played since"] };

function verdictChip(last) {
  if (!last) return chip("nm", "dashed", "never");
  const v = VERDICTS.find((x) => x[0] === last.verdict) || ["", last.verdict, "info"];
  return chip(last.verdict === "passed" ? "good" : last.verdict === "failed" ? "critical" : "nm", v[2], v[1] + " · " + String(last.at || "").slice(0, 10));
}

/* The one signed record: a part (or the whole build), the verdict, notes. */
export function recordDialog(pid, data, part, done) {
  const sel = h("select", { class: "w-select", id: "pt-part", "data-key": "pt-part" },
    h("option", { value: "*" }, "The whole build"),
    (data.rows || []).filter((r) => !r.area).map((r) => h("option", { value: r.key, selected: r.key === part || null }, r.label)));
  const radios = h("fieldset", { class: "pt-verdicts" }, h("legend", null, "How did it go?"), VERDICTS.map(([v, label, ic], i) =>
    h("label", { class: "check" }, h("input", { type: "radio", name: "pt-v", value: v, checked: i === 0 || null, "data-key": "pt-v:" + v }), icon(ic), " " + label)));
  const notes = h("textarea", { id: "pt-notes", rows: "3", "data-key": "pt-notes", placeholder: "What you saw (optional)" });
  const go = button("Record it", { icon: "check", kind: "primary", key: "pt-record", "data-control": "playtest_record", onclick: async () => {
    if (!needPerson()) return;
    const verdict = (document.querySelector('input[name="pt-v"]:checked') || {}).value;
    go.disabled = true;
    try {
      const out = await api("POST", "/api/projects/" + enc(pid) + "/playtest",
        Object.assign({ subsystem: sel.value, verdict, notes: notes.value }, signed()));
      closeModal();
      say(out.said, verdict === "failed" ? "warning" : "good");
      const offer = verdict === "failed" ? { part: sel.value === "*" ? null : sel.value, notes: notes.value } : null;
      if (done) done(out.playtest, offer);
      if (offer && !document.querySelector('[data-panel="playtest"]')) {
        const toast = document.querySelector("#status .toast");
        if (toast) toast.insertBefore(button("Report what failed as an issue", { icon: "flag", kind: "tiny primary", key: "pt-offer-report",
          "data-control": "playtest_report", onclick: () => { toast.remove(); issueDialog(pid, out.playtest || data, offer.part, done, offer.notes); } }), toast.lastElementChild);
      }
    } catch (e) { go.disabled = false; say("Not recorded: " + e.message, "warning"); }
  } });
  openModal(data.game ? "Record a play-test" : "Record a try", h("div", { class: "pt-form" },
    h("p", { class: "small muted" }, "Build " + ((data.build || {}).revision || "not read") + ". Signed with your name and kept in the project's record; nothing is written into its folder."),
    h("label", { for: "pt-part" }, "What you played"), sel, radios, h("label", { for: "pt-notes" }, "Notes"), notes,
    h("div", { class: "btns" }, go, button("Cancel", { kind: "small", onclick: () => closeModal() }))), { icon: "gamepad" });
}

function rowDrawer(pid, data, r, repaint) {
  const issues = (r.issues || []).map((i) => h("li", null, h("b", null, i.id + ": "), i.title, " ",
    h("small", { class: "muted mono" }, (i.path || "") + (i.line ? ":" + i.line : ""))));
  const reported = ((r.reported || {}).items || []).map((i) => h("li", null,
    chip(i.state === "open" ? "warning" : "neutral", null, i.state || "open"), " ",
    h("a", { href: i.href }, i.card), " " + i.title));
  const laws = (r.sample || []).map((s) => h("li", null, s.said, s.ref ? h("small", { class: "muted mono" }, " " + s.ref) : null));
  openDrawer({ title: r.label, sub: r.path || "", icon: "gamepad",
    state: { tone: STATE[r.state] ? STATE[r.state][0] : "neutral", icon: STATE[r.state] ? STATE[r.state][1] : "info", text: STATE[r.state] ? STATE[r.state][2] : r.state },
    what: r.why + ".", source: r.path ? { path: r.path, label: "Where its behaviours are stated" } : null,
    steps: r.last ? [{ icon: "gamepad", text: "Last played: " + ((VERDICTS.find((v) => v[0] === r.last.verdict) || [0, r.last.verdict])[1])
      + (r.last.notes ? " (" + r.last.notes + ")" : "") + " by " + (r.last.person || "someone"), at: r.last.at,
      tone: r.last.verdict === "passed" ? "good" : r.last.verdict === "failed" ? "critical" : "nm",
      href: "#/p/" + enc(pid) + "/ledger" }].concat((r.commits || []).map((c) => ({ icon: "code", text: "Changed in commit " + c, tone: "neutral" })))
      : (r.commits || []).map((c) => ({ icon: "code", text: "Changed in commit " + c, tone: "neutral" })),
    stepsTitle: "Its last play-test and the changes since",
    body: h("div", null,
      laws.length ? h("section", { class: "td-sec" }, h("h3", { class: "td-sec-h" }, icon("list"), h("span", null, "Behaviours to check in play (" + (r.laws || 0) + ")")), h("ul", { class: "plain pt-laws" }, laws)) : null,
      issues.length ? h("section", { class: "td-sec" }, h("h3", { class: "td-sec-h" }, icon("alert"), h("span", null, plural(r.open || 0, "open issue"))), h("ul", { class: "plain" }, issues)) : null,
      reported.length ? h("section", { class: "td-sec", "data-key": "pt-drawer-reported" },
        h("h3", { class: "td-sec-h" }, icon("flag"), h("span", null, "Reported from play-tests (" + ((r.reported || {}).count || reported.length) + ")")),
        h("ul", { class: "plain" }, reported)) : null),
    actions: [
      r.area ? null : { label: data.game ? "Record a play-test of it" : "Record a try of it", icon: "gamepad", kind: "primary", key: "pt-row-record", control: "playtest_record",
        onclick: (e, d) => { d.close(); recordDialog(pid, data, r.key, repaint); } },
      r.area ? null : { label: "Report an issue in it", icon: "alert", key: "pt-row-issue", control: "playtest_report",
        onclick: (e, d) => { d.close(); issueDialog(pid, data, r.key, repaint); } },
      { label: "Ask Rihma what to check", icon: "sparkles", key: "pt-row-ask", control: "assistant", onclick: async (e, d) => {
        d.close(); const m = await import("./assistant.js"); m.openAssistant(); m.send("What should I play-test in " + r.label + ", and what should I check?"); } },
    ].filter(Boolean), record: { key: r.key, path: r.path, changed: r.changed, open: r.open, laws: r.laws, with_test: r.with_test }, recordId: r.key });
}

function table(pid, data, repaint) {
  const head = h("div", { class: "pt-row pt-head", role: "row" }, ["Part", "Behaviours", "Changed since played", "Open issues", "Last play-test"]
    .map((t) => h("span", { role: "columnheader" }, t)));
  const rows = data.rows.map((r) => h("button", { type: "button", class: "pt-row st-" + (STATE[r.state] || ["neutral"])[0], role: "row",
    "data-part": r.key, "data-control": "playtest_map", "aria-label": r.label + ": " + r.why, onclick: () => rowDrawer(pid, data, r, repaint) },
  h("span", { class: "pt-name", role: "cell" }, icon((STATE[r.state] || ["", "info"])[1]), " " + r.label),
  h("span", { role: "cell" }, r.laws ? [meter(r.with_test, r.laws, { color: "var(--accent)" }), h("small", null, " " + r.laws + " · " + r.with_test + " name a test")] : h("small", { class: "muted" }, "not mapped")),
  h("span", { role: "cell" }, r.changed ? chip("warning", "code", plural(r.changed, "commit")) : h("small", { class: "muted" }, "unchanged")),
  h("span", { role: "cell" }, r.open ? chip("warning", "alert", String(r.open)) : h("small", { class: "muted" }, "none"), " ", reportedChip(r)),
  h("span", { role: "cell" }, r.area ? h("small", { class: "muted" }, "a code area") : verdictChip(r.last))));
  return h("div", { class: "pt-table", role: "table", "aria-label": "What to play-test, first on top" }, head, rows);
}

function extras(pid, data) {
  const out = [reportedList(pid, data)].filter(Boolean);
  if (data.unmapped && data.unmapped.count) {
    out.push(h("details", { class: "pt-more" }, h("summary", null, plural(data.unmapped.count, "open issue") + " not tied to a part"),
      h("ul", { class: "plain" }, data.unmapped.items.map((i) => h("li", null, h("b", null, (i.id || "") + ": "), i.title, " ",
        h("small", { class: "muted mono" }, (i.path || "") + (i.line ? ":" + i.line : "")))))));
  }
  if ((data.try || []).length) {
    out.push(h("details", { class: "pt-more" }, h("summary", null, plural(data.try.length, "acceptance check") + " of its contract not proven yet"),
      h("ul", { class: "plain" }, data.try.map((i) => h("li", null, h("b", null, i.criterion + ": "), i.text))),
      h("p", null, h("a", { href: "#/p/" + enc(pid) + "/try" }, "Open Try it"))));
  }
  out.push(data.signals ? h("p", { class: "small" }, icon("signal"), " What people reported: " + data.signals.line + " ",
    h("a", { href: "#/square" }, "Open the square"))
    : h("p", { class: "small muted" }, icon("signal"), " No feedback from players or users is collected for it yet. ",
      ask("How do I collect player and user feedback for this project?", "Ask Rihma how", "pt-signals-ask")));
  return out;
}

/* The section: the build, what to test first, and the record button. */
export function playtestSection(pid) {
  const box = h("section", { class: "card pt", "data-panel": "playtest", "aria-labelledby": "pt-h" }, h("p", { class: "muted" }, "Reading what changed…"));
  const paint = (given, offer) => (given ? Promise.resolve(given) : api("GET", "/api/projects/" + enc(pid) + "/playtest")).then((data) => {
    const b = data.build || {};
    const green = b.tests === "passed" ? chip("good", "check-circle", "tests green") : b.tests === "failed" ? chip("critical", "x-circle", "tests failing")
      : b.tests === "not_measured" ? chip("nm", "dashed", "tests could not run here") : chip("nm", "dashed", "tests not run");
    const head = h("header", { class: "card-head" }, h("h3", { class: "card-t", id: "pt-h" }, icon("gamepad"), data.game ? " What to play-test now" : " What to try now"),
      h("span", { class: "card-tools" }, chip("neutral", "code", "build " + (b.revision || "not read")), green,
        button(data.game ? "Record a play-test" : "Record a try", { icon: "gamepad", kind: "small primary", key: "pt-record-open", "data-control": "playtest_record",
          onclick: () => recordDialog(pid, data, null, (v, o) => paint(v, o)) }), reportButton(pid, data, (v) => paint(v))));
    const offerBox = offer ? h("div", { class: "toast-inline warning pt-offer", "data-key": "pt-fail-offer" },
      icon("alert"), h("span", null, "Recorded as failed in play."),
      button("Report what failed as an issue", { icon: "flag", kind: "tiny primary", key: "pt-offer-report",
        "data-control": "playtest_report", onclick: () => issueDialog(pid, data, offer.part, (v) => paint(v), offer.notes) }),
      button("Dismiss", { kind: "tiny quiet", key: "pt-offer-dismiss",
        onclick: (e) => e.currentTarget.closest(".pt-offer").remove() })) : null;
    if (!data.rows.length) {
      fill(box, head, offerBox, h("div", { class: "nm-box" }, icon("dashed"), h("div", null, h("b", null, "Nothing to point at yet"), h("p", null, data.said),
        h("div", { class: "btns" }, h("a", { class: "btn small", href: data.map_href }, icon("arrow-right"), h("span", { class: "lbl" }, "Map where it states its behaviours")),
          ask("Where does this project keep its requirements, and can you map them?", "Ask Rihma to find them", "pt-map-ask")))));
      return;
    }
    fill(box, head, offerBox, h("p", { class: "pt-said", "data-ud": "" }, data.said),
      data.mapped ? null : h("p", { class: "small muted" }, "No behaviours are mapped yet, so these are the code areas that changed. ",
        h("a", { href: data.map_href }, "Map where it states its behaviours")),
      table(pid, data, (v, o) => paint(v, o)), extras(pid, data));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "nm-box" }, icon("alert"), " The play-test map could not be read: " + e.message + ".")); });
  paint();
  return box;
}
