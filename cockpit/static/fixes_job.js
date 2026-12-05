/* A batch of Rihma's fixes followed while it runs (kernel/fixes.py, cockpit/fixes_routes.py, FR-FIX1-AC-7).

   Apply (or Dismiss everywhere) sends the batch with background: true and gets 202 {batch, said} at once: the batch
   runs on Jobs (kernel/batch_jobs.py) while the person goes on. followFixes shows one live line in the status
   region (how many items of all are done, and what runs now), read again from GET /api/jobs/batches until that
   batch ends; then it says the outcome in the batch's own numbers (applied, refused with the first why, held back)
   and calls done(), so the page redraws around what changed. The line links to Jobs, where the batch can be stopped.
   Classes only (the CSP): core.css's toast; fx-live only names the line. */

import { h, icon, api, say, AuthError } from "./core.js";

const POLL_MS = 900;
const MAX_TRIES = 800;          // about twelve minutes of polling; Jobs keeps following it after that

function outcome(b, word) {
  if (!b) return "it ended; Jobs shows how.";
  const res = b.result || {};
  const failed = (b.items || []).filter((i) => i.state === "failed");
  const parts = [(res.applied || 0) + " " + word];
  if (res.refused) parts.push(res.refused + " refused" + (failed.length ? " (" + failed[0].label + ": " + failed[0].why + ")" : ""));
  if (res.held) parts.push(res.held + " held back");
  if (b.state === "cancelled") parts.push("stopped by a person");
  return parts.join(", ") + ".";
}

/* Follow the batch ``started`` (the 202 reply) until it ends; ``title`` names it, ``word`` what each item did. */
export function followFixes(started, title, done, word) {
  const region = document.querySelector("#status");
  const text = h("span", { "data-key": "fx-live-t" }, started.said || title);
  const line = h("div", { class: "toast info fx-live", role: "status", "aria-live": "polite", "data-batch": started.batch || "",
    "data-key": "fx-live" }, icon("refresh"), text, " ", h("a", { href: "#/jobs", "data-key": "fx-live-jobs" }, "Follow it on Jobs"));
  if (region) region.replaceChildren(line);
  let tries = 0;
  const tick = async () => {
    let b = null;
    try {
      const d = await api("GET", "/api/jobs/batches");
      b = (d.live || []).find((x) => x.id === started.batch) || null;
    } catch (e) { if (e instanceof AuthError) return; }
    if (b && b.state === "running" && tries++ < MAX_TRIES) {
      text.textContent = title + ": " + b.steps_done + " of " + b.steps_total + " done" + (b.now ? " · " + b.now : "");
      setTimeout(tick, POLL_MS);
      return;
    }
    if (line.isConnected) line.remove();
    const bad = !b || b.state !== "done" || (b.result || {}).refused;
    say(title + ": " + (b && b.state === "running" ? "still running; Jobs follows it." : outcome(b, word || "applied")), bad ? "warning" : "good");
    if (done) done();
  };
  setTimeout(tick, 250);
}
