/* What holds a decision and what stops an agent, on a project's Decision Evidence Object (FR-QRM1, FR-PTH1).

   holdsLines(pid) reads the project's quorum (GET /api/projects/<pid>/quorum) and offers to change how many people
   approve a change, enforcement, road or deploy-gate card (PUT, signed: business owner, product owner, IT or
   compliance; working alone it says the quorum steps aside), and whether the path guard is enforced on the connected
   sessions, per folder (GET /api/projects/<pid>/path-guard/enforced). */
import { h, fill, api, enc, button, say, signed, needPerson } from "./core.js";

function quorumLine(pid, box) {
  api("GET", "/api/projects/" + enc(pid) + "/quorum").then((q) => {
    const n = h("select", { "data-key": "quorum-n", "aria-label": "Approvals needed" },
      [1, 2, 3, 4, 5].map((i) => h("option", { value: String(i), selected: i === q.required_approvals }, String(i))));
    const set = button("Set", { kind: "tiny", key: "quorum-set", control: "quorum_set", onclick: async () => {
      if (!needPerson()) return;
      try {
        const out = await api("PUT", "/api/projects/" + enc(pid) + "/quorum", Object.assign({
          required_approvals: Number(n.value), no_self_approval: q.no_self_approval,
          require_touched_lenses: q.require_touched_lenses }, signed()));
        say(out.steps_aside || ("Quorum set: " + out.required_approvals + " approval" + (out.required_approvals === 1 ? "" : "s") + "."), "good");
      } catch (e) { say("Not set: " + e.message, "warning"); }
    } });
    fill(box, h("span", null, "Quorum: "), n, h("span", { class: "muted" }, " approval(s) before a change, enforcement, road or deploy-gate card is approved "), set);
  }).catch(() => {});
}

export function holdsLines(pid) {
  const quorum = h("p", { class: "small", "data-key": "deo-quorum", "data-control": "quorum_set" });
  const guard = h("p", { class: "small", "data-key": "deo-path-guard", "data-control": "path_guard_enforced" });
  quorumLine(pid, quorum);
  api("GET", "/api/projects/" + enc(pid) + "/path-guard/enforced").then((g) => fill(guard, "Path guard: " + g.said)).catch(() => {});
  return h("div", { class: "deo-holds" }, quorum, guard);
}
