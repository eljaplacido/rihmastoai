/* Health's checks run again as one job (FR-HLT2; kernel/checks_batch.py), followed item by item, on Jobs too.

     projectSweepBar    a project's Enable & run recommended and Run all checks now: one POST /api/checks/run each
     runCauseButton     a cause's row on the cause board: Run again (N), the cause's checks as one job
     everywhereBar      the Health page's head: Run every failing check again, Run every project's checks

   Each sends one signed POST /api/checks/run and follows GET /api/checks/run/progress inline; the batch is on Jobs
   (#/jobs), where Stop is. A refused enable or run is said with the kernel's words. Classes only (health.css). */

import { h, api, act, say, signed, needPerson, enc, button, plural } from "./core.js";
import { watch } from "./progress.js";

const RUN = "/api/checks/run";
const checksOf = (pid) => "/api/projects/" + enc(pid) + "/checks";

/* Start one batch and follow it in ``box``; ``again`` redraws when it ends. */
async function runBatch(box, body, again, title) {
  if (!needPerson()) return;
  const out = await api("POST", RUN, Object.assign(body, signed()));
  const said = [out.said + "."];
  if (out.enabled && out.enabled.enabled.length) said.push("Turned on: " + out.enabled.enabled.join(", ") + ".");
  if (out.enabled && out.enabled.refused.length) said.unshift("Not everything went through: not turned on: " + out.enabled.refused.join("; ") + ".");
  if (out.refused) said.push(plural(out.refused, "check") + " not yours to run here: each says why on Jobs.");
  say(said.join(" "), out.enabled && out.enabled.refused.length ? "warning" : "info");
  const w = watch({ url: RUN + "/progress", title: title || "Running checks again", id: "hl-batch-prg", icon: "play", compact: true,
    control: "health_run_all", fresh: true, onEnd: () => again() });
  w.release();                       // the batch is registered: what the route answers now is this run
  box.replaceChildren(w.el, h("p", { class: "small muted hl-batch-jobs" }, "Also on ",
    h("a", { href: "#/jobs", "data-key": "hl-batch-jobs" }, "Jobs"), ", item by item, where Stop is."));
}

/* The suggested checks that can be enabled as they are, and every enabled one, as one job each. */
export function projectSweepBar(pid, data, again) {
  const rec = data.recommended || { kinds: [], missing: [] };
  const ready = rec.ready || rec.missing || [];
  // nothing on and nothing suggested waits: the four kinds every project can start from (as before)
  const fallback = !ready.length && !data.checks.length && !(rec.waiting || []).length
    ? ["secrets", "ci", "dependencies", "tests"].filter((k) => (data.catalogue || []).some((c) => c.kind === k)) : [];
  const bar = h("div", { class: "btns", "data-key": "hl-sweep" });
  const live = h("div", { class: "hl-batch", "aria-live": "polite" });
  if (ready.length || fallback.length) {
    bar.append(button("Enable & run recommended (360°)", { icon: "sparkles", kind: "primary small", key: "hl-rec-360",
      control: "health_run_all", onclick: () => act(bar, async () => {
        if (!needPerson()) return;
        for (const k of fallback) {          // only when nothing is suggested: enabled one by one, said if refused
          try { await api("POST", checksOf(pid) + "/" + enc(k) + "/enable", Object.assign({ config: {}, every: "1d", on_fail: [] }, signed())); }
          catch (e) { say(k + ": " + e.message, "warning"); }
        }
        await runBatch(live, { projects: [pid], enable_recommended: ready.length > 0 }, again, "Enabling and running the recommended checks");
      }) }));
  }
  if ((rec.waiting || []).length) {
    bar.append(h("p", { class: "small muted hl-waiting", "data-key": "hl-waiting" }, "Suggested, waiting: "
      + rec.waiting.map((w) => w.label + " (" + w.why + ")").join("; ") + "."));
  }
  if ((data.checks || []).length) {
    bar.append(button("Run all checks now (" + data.checks.length + ")", { icon: "play", kind: ready.length ? "small" : "primary small",
      key: "hl-run-all", control: "health_run_all",
      onclick: () => act(bar, () => runBatch(live, { projects: [pid] }, again, "Running all " + data.checks.length + " checks")) }));
  }
  return bar.childNodes.length ? h("div", { class: "hl-sweep" }, bar, live) : null;
}

/* A cause's checks, run again as one job, from its row on the cause board. */
export function runCauseButton(g, again) {
  const n = (g.projects || []).length;
  if (!n) return null;
  const live = h("span", { class: "hl-batch", "aria-live": "polite" });
  const b = button("Run again (" + n + ")", { icon: "refresh", kind: "small", key: "hl-cause-run:" + g.id, control: "health_run_cause",
    onclick: () => act(b.parentNode, () => runBatch(live, { cause: g.id }, again, "Running " + g.title + " again")) });
  return [b, live];
}

/* The Health page's head: every failing check, or every project's checks, as one job. */
export function everywhereBar(data, again) {
  const any = (data.projects || []).some((p) => (p.checks || []).length);
  if (!any) return null;
  const live = h("div", { class: "hl-batch", "aria-live": "polite" });
  const bar = h("div", { class: "btns hl-everywhere", "data-key": "hl-everywhere" });
  if ((data.causes || []).some((g) => g.realness !== "noise")) {
    bar.append(button("Run every failing check again", { icon: "refresh", kind: "small primary", key: "hl-run-failing", control: "health_run_cause",
      onclick: () => act(bar, () => runBatch(live, { failing: true }, again, "Running every failing check again")) }));
  }
  bar.append(button("Run every project's checks", { icon: "play", kind: "small", key: "hl-run-every", control: "health_run_all",
    onclick: () => act(bar, () => runBatch(live, {}, again, "Running every project's checks")) }));
  return h("div", { class: "hl-sweep" }, bar, live);
}
