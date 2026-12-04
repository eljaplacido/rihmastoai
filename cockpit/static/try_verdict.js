/* A tester's verdict on a fix in the build they try (FR-SGA1): Works now, or Still broken in their own words (a new
   change naming the report and the build), signed (POST /api/projects/{pid}/try/verdict; kernel/signal_try_verdict.py).
   An item with a verdict shows it as a chip; Your reports say "you confirmed it" or "you reopened it: C-n". 100%
   CSP-safe: classes only (square.css). */

import { h, chip, api, button, say, signed, needPerson, enc, AuthError } from "./core.js";

async function judge(pid, body, done) {
  if (!needPerson()) return;
  try {
    const out = await api("POST", "/api/projects/" + enc(pid) + "/try/verdict", Object.assign(body, signed()));
    done(out);
  } catch (e) {
    if (!(e instanceof AuthError)) say(e.message, "warning");
  }
}

export function verdictChip(v) {
  if (!v) return null;
  return v.verdict === "confirmed" ? chip("good", "check-circle", "You confirmed it" + (v.by ? " (" + v.by + ")" : ""))
    : chip("warning", "undo", "Still broken: " + (v.card || "filed again"));
}

// Works now and Still broken for one item to test in the build; repaint() reads Try it again.
export function verdictButtons(pid, build, r, repaint) {
  if (r.verdict) return h("div", { class: "btns tb-verdict" }, verdictChip(r.verdict));
  const words = h("input", { class: "inp tb-words", maxlength: "1000", placeholder: "What still happens in this build",
    "aria-label": "What still happens with " + (r.text || r.ref), "data-key": "tb-words:" + r.ref, hidden: true });
  const still = button("Still broken", { icon: "undo", kind: "small quiet", key: "tb-reopen:" + r.ref, "data-control": "try_reopen",
    onclick: () => {
      if (words.hidden) { words.hidden = false; words.focus(); return; }
      if (!words.value.trim()) { say("Say what still happens first.", "warning"); words.focus(); return; }
      judge(pid, { signal: r.ref, build: build.id, verdict: "reopen", words: words.value.trim() }, (out) => {
        say("Filed again as " + out.card + ", naming this report and " + build.label + ".", "good"); repaint();
      });
    } });
  return h("div", { class: "btns tb-verdict" },
    button("Works now", { icon: "check", kind: "small", key: "tb-confirm:" + r.ref, "data-control": "try_confirm",
      onclick: () => judge(pid, { signal: r.ref, build: build.id, verdict: "confirm" }, () => {
        say("Confirmed: it works in " + build.label + ".", "good"); repaint();
      }) }),
    words, still);
}

// Your reports: what you said of the fix.
export function yourVerdict(r) {
  const v = r.verdict;
  if (!v) return null;
  return h("p", { class: "small" }, v.verdict === "confirmed" ? "You confirmed it in " + (v.build_label || v.build) + "."
    : "You reopened it in " + (v.build_label || v.build) + ": " + (v.card || ""));
}
