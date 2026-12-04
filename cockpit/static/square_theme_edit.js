/* A theme on the Square edited by a person (FR-SGA1): Rename (a person's name instead of the rule's), Merge into
   another theme, Not a theme (noise, with why); and Make changes from all open themes at once. Each is a signed write
   through the Square's own write() (POST /api/projects/{pid}/signal-themes/rename, /merge, /noise, /change-all;
   kernel/signal_theme_edits.py, kernel/signal_theme_all.py). An edit whose theme is no longer found is said, never
   dropped. 100% CSP-safe: classes only (square.css). */

import { h, icon, enc, say, plural, button } from "./core.js";

const base = (pid) => "/api/projects/" + enc(pid) + "/signal-themes/";
const openChange = (t) => t.change && t.change.state === "open";

// The theme drawer's edit fields and actions; themes: every theme on the Square (the merge target is one of its
// project's others). write(path, body, done) is the Square's signed write; done(words) closes and repaints.
export function themeMenu(t, themes, write, done) {
  const others = (themes || []).filter((x) => x.project === t.project && x.key !== t.key);
  const name = h("input", { class: "inp", maxlength: "80", value: t.label, "aria-label": "The theme's name", "data-key": "sq-th-name" });
  const into = h("select", { class: "inp", "aria-label": "Merge into this theme", "data-key": "sq-th-into" },
    h("option", { value: "" }, "Merge into…"), others.map((x) => h("option", { value: x.key }, x.label + " (" + x.total + ")")));
  const why = h("input", { class: "inp", maxlength: "300", "aria-label": "Why the theme is noise",
    placeholder: "Why it is not a theme (a test run, a bot…)", "data-key": "sq-th-why" });
  const held = openChange(t) ? h("p", { class: "small muted" }, icon("info"), " " + t.change.card + " covers this theme: decide it first, then merge it or mark it noise.") : null;
  const body = h("div", { class: "sqs-theme-edit", "data-key": "sq-th-edit:" + t.key },
    h("label", { class: "small", "data-control": "signal_theme_rename" }, "Name ", name),
    others.length && !openChange(t) ? h("label", { class: "small", "data-control": "signal_theme_merge" }, "Merge ", into) : null,
    openChange(t) ? held : h("label", { class: "small", "data-control": "signal_theme_noise" }, "Noise ", why));
  const actions = [
    { label: "Rename", icon: "edit", key: "sq-th-rename", control: "signal_theme_rename", onclick: () => {
      const label = name.value.trim();
      if (label.length < 2 || label === t.label) { say("Give the theme a new name of 2 to 80 characters.", "warning"); name.focus(); return; }
      write(base(t.project) + "rename", { theme: t.key, label }, () => done(t.label + " is named " + label + "."));
    } },
    others.length && !openChange(t) ? { label: "Merge into…", icon: "merge", key: "sq-th-merge", control: "signal_theme_merge", onclick: () => {
      if (!into.value) { say("Pick the theme to merge it into.", "warning"); into.focus(); return; }
      write(base(t.project) + "merge", { theme: t.key, into: into.value }, (out) => done(t.label + " is merged into " + out.label + "."));
    } } : null,
    openChange(t) ? null : { label: "Not a theme (noise)", icon: "x", key: "sq-th-noise", control: "signal_theme_noise", onclick: () => {
      if (!why.value.trim()) { say("Say why it is not a theme first.", "warning"); why.focus(); return; }
      write(base(t.project) + "noise", { theme: t.key, reason: why.value.trim() }, () => done(t.label + " and its signals leave every count."));
    } },
  ].filter(Boolean);
  return { body, actions };
}

// "Make changes from all N open themes": shown when at least two open themes have no open change; one signed batch
// per project they are on.
export function allThemesButton(d, write, repaint) {
  const left = (d.themes || []).filter((t) => t.undecided && !openChange(t));
  if (left.length < 2) return null;
  const projects = [...new Set(left.map((t) => t.project))];
  return button("Make changes from all " + left.length + " open themes", { icon: "plus", kind: "small", key: "sq-themes-all", "data-control": "signal_themes_all",
    onclick: async () => {
      let made = 0, skipped = 0;
      for (const pid of projects) {
        const out = await write(base(pid) + "change-all", {}, null);
        if (!out) return;
        made += out.made.length;
        skipped += out.skipped.length;
      }
      say(plural(made, "change") + " made from the open themes" + (skipped ? "; " + skipped + " skipped (each says why on its theme)" : "") + ".", "good");
      repaint();
    } });
}

// "+n joined since": signals that arrived after the theme's change was made and joined it.
export function joinedSince(t) {
  const n = t.change && t.change.joined;
  return n ? " +" + n + " joined since" : "";
}

// An edit whose theme is no longer found (word clusters shift as signals arrive): said, never dropped silently.
export function staleNote(d) {
  const rows = d.stale_edits || [];
  if (!rows.length) return null;
  return h("p", { class: "note small", "data-key": "sq-stale-edits" }, icon("info"), " ",
    h("span", { "data-ud": "" }, rows.map((s) => s.label + ": " + s.said).join("; ")));
}

// The themes a person marked noise: who and why, and Count it again (POST .../signal-themes/noise {theme, undo: true}),
// so a noise mark never makes a theme vanish without trace. The old mark stays in the ledger.
export function noiseThemes(d, write, repaint) {
  const rows = d.noise_themes || [];
  if (!rows.length) return null;
  return h("div", { class: "note small", "data-key": "sq-noise-themes" }, h("p", null, icon("info"), " Marked noise, out of every count:"),
    h("ul", { class: "plain" }, rows.map((m) => h("li", { "data-key": "sq-noise-theme:" + m.project + ":" + m.theme },
      h("span", { "data-ud": "" }, m.label + " (" + plural(m.signals, "signal") + "): by " + m.by + ", " + m.why), " ",
      button("Count it again", { icon: "undo", kind: "small quiet", key: "sq-th-unnoise:" + m.theme, "data-control": "signal_theme_unnoise",
        aria: "Count " + m.label + " again", onclick: () => write(base(m.project) + "noise", { theme: m.theme, undo: true }, () => {
          say(m.label + " is a theme again: its signals count.", "good"); repaint();
        }) })))));
}
