// Insights from elsewhere (FR-INS3, FR-INS4): the card at the top of Insights (all projects) and of a project's
// Insights tab. Its sources (feeds) with how each was last read (a feed not read now says why and its fix, never 0),
// what came in by state, a batch bar that accepts or dismisses in one signed call, a paste fold, the form that adds a
// source, and a push token shown once. Strict CSP: no inline handlers or styles; every listener goes through h().
import {
  S, h, fill, icon, api, say, button, chip, card, segmented, signed, needPerson, enc, ago, act, FACTORY_PID,
} from "./core.js";
import { emptyWhat, emptyHow, emptyState } from "./words.js";
import { openDrawer } from "./tracedrawer.js";

const KIND_ICON = { folder: "folder", machine: "server", git: "merge", https: "globe", push: "upload",
  agent: "bot", paste: "edit" };
const KIND_WORD = { folder: "folder", machine: "folder on a machine", git: "repository", https: "address", push: "push",
  agent: "coding agents", paste: "pasted" };
const FILTERS = [["unvetted", "To vet"], ["accepted", "Accepted"], ["dismissed", "Dismissed"], ["duplicate", "Duplicates"]];
const REASONS = [["not_now", "Not now"], ["duplicate", "Duplicate"], ["wrong_project", "Wrong project"],
  ["not_true", "Not true"], ["other", "Other"]];

const plural = (n, one, many) => n + " " + (n === 1 ? one : (many || one + "s"));
const platform = (pid) => !pid || pid === FACTORY_PID;
const where = (pid) => (platform(pid) ? {} : { project: pid });
const hours = (hh) => (hh === null || hh === undefined ? "" : hh < 48 ? Math.round(hh) + " h" : Math.round(hh / 24) + " days");

// The card: pid null for all projects (Rihmasto's own feeds and the unrouted items, with every project's count).
export function insightsInCard(pid) {
  const box = h("div", { class: "insin-body" }, h("p", { class: "muted small" }, "Reading what came in…"));
  const st = { pid: pid || FACTORY_PID, filter: "unvetted", ticked: new Set(), data: null };
  const el = card({ title: "Insights from elsewhere", icon: "inbox", id: "insights-in", cls: "insin-card",
    info: "Analyses and improvement ideas made elsewhere (another assistant, a notes folder, a monitoring system, a "
      + "research job) arrive here through one record shape: Markdown with front matter, or JSON lines. Each waits "
      + "unvetted, masked and attributed, until a person accepts it as a change or dismisses it with a reason. "
      + "A source that cannot be read now says why and how to fix it; it is never counted as zero." }, box);
  const marks = { "data-key": "ins-in-card", "data-panel": "insights-in", "data-control": "insights_in" };
  Object.entries(marks).forEach(([k, v]) => el.setAttribute(k, v));
  st.box = box;
  load(st).catch(() => {});
  return el;
}

async function load(st) {
  try {
    if (platform(st.pid)) {
      const all = await api("GET", "/api/insights-in");
      st.data = Object.assign({}, all.platform, { across: all.projects || [] });
    } else {
      st.data = await api("GET", "/api/projects/" + enc(st.pid) + "/insights-in");
    }
  } catch (e) {
    fill(st.box, h("div", { class: "nm-box err", role: "note" }, icon("alert"),
      h("div", null, h("b", null, "Could not be read"), h("p", null, e.message + ". Nothing here means zero."))));
    return;
  }
  draw(st);
}

function draw(st) {
  const d = st.data;
  if (!d.feeds.length && !d.items.length && !(d.across || []).some((r) => r.project !== FACTORY_PID)) {
    fill(st.box, h("div", { "data-key": "ins-in-empty" }, emptyState("insights_in", null, { icon: "inbox" }),
      addSource(st), pasteFold(st)));   // what would appear and how it gets there (FR-UXO1)
    return;
  }
  fill(st.box, headLine(st), acrossRows(st), feedsRow(st), itemsBlock(st), batchBar(st), addSource(st), pasteFold(st));
}

function headLine(st) {
  const c = st.data.counts;
  const parts = [plural(c.unvetted, "to vet", "to vet") + " from " + plural(st.data.feeds.length, "source")];
  if (c.likely_duplicates) parts.push(plural(c.likely_duplicates, "likely duplicate"));
  if (st.data.oldest_wait_h) parts.push("oldest " + hours(st.data.oldest_wait_h));
  const scope = st.data.feed_scope === "home" ? "Routed here from a feed for all projects"
    : platform(st.pid) ? "Feeds for all projects" : "This project's feeds";
  const rate = c.acceptance_rate === null ? chip("nm", "info", "acceptance rate: not measured yet")
    : chip("info", "check", Math.round(c.acceptance_rate * 100) + "% accepted");
  return h("div", { class: "insin-head", "data-key": "ins-in-head" }, h("p", { class: "insin-line" }, parts.join(" · ")),
    chip("neutral", "layers", scope, { "data-key": "ins-in-scope" }), rate);
}

function acrossRows(st) {
  const rows = (st.data.across || []).filter((r) => r.project !== FACTORY_PID && r.unvetted);
  if (!rows.length) return null;
  return h("ul", { class: "insin-across" }, rows.map((r) => h("li", null,
    h("a", { href: "#/p/" + enc(r.project) + "/insights" }, r.title || r.project), " · " + plural(r.unvetted, "to vet", "to vet")
      + (r.unreachable ? " · " + plural(r.unreachable, "source") + " not read now" : ""))));
}

// -- sources ------------------------------------------------------------------------------------------------

function feedsRow(st) {
  if (!st.data.feeds.length) return null;
  return h("div", { class: "insin-feeds", "data-key": "ins-in-feeds" }, st.data.feeds.map((f) => feedChip(st, f)));
}

function feedChip(st, f) {
  const r = f.read || {};
  const stopped = f.state !== "active";
  const tone = stopped ? "neutral" : r.state === "not_read_now" ? "warning" : r.state === "read" ? "good" : "nm";
  const tools = [];
  if (!stopped && ["folder", "machine", "git", "https"].includes(f.kind)) {
    tools.push(button("Read now", { icon: "refresh", kind: "ghost", "data-control": "insights_in_feed_read",
      key: "ins-in-read-" + f.id, onclick: (e) => write(st, e, "/api/insight-feeds/" + f.id + "/read", where(st.pid)) }));
  }
  if (!stopped && f.kind === "push") {
    tools.push(button("Make a token", { icon: "key", kind: "ghost", "data-control": "insights_in_token",
      key: "ins-in-token-" + f.id, onclick: (e) => makeToken(st, e, f) }));
    (f.tokens || []).filter((t) => t.state === "live").forEach((t) => tools.push(button("Revoke " + t.id,
      { icon: "x", kind: "ghost", "data-control": "insights_in_token_revoke", key: "ins-in-revoke-" + t.id,
        onclick: (e) => write(st, e, "/api/insight-feeds/" + f.id + "/token/revoke", Object.assign({ token: t.id }, where(st.pid))) })));
  }
  if (!stopped && !["agent", "paste"].includes(f.kind)) {
    tools.push(button("Stop", { icon: "pause", kind: "ghost", "data-control": "insights_in_feed_stop", key: "ins-in-stop-" + f.id,
      onclick: (e) => write(st, e, "/api/insight-feeds/" + f.id + "/stop", where(st.pid)) }));
  }
  return h("div", { class: "insin-feed", "data-key": "ins-in-feed-" + f.id },
    h("div", { class: "insin-feed-t" }, icon(KIND_ICON[f.kind] || "inbox"), h("b", null, f.label),
      h("span", { class: "muted small" }, " " + f.id + " · " + (KIND_WORD[f.kind] || f.kind) + (f.machine ? " on " + f.machine : ""))),
    chip(tone, null, stopped ? "stopped" : r.said || "Not read yet"),
    f.sends ? h("span", { class: "muted small", "data-key": "ins-in-sends-" + f.id }, f.sends) : null,
    r.state === "not_read_now" ? notRead(f) : null, h("div", { class: "insin-tools" }, tools));
}

function notRead(f) {
  const r = f.read;
  return h("details", { class: "insin-notread", "data-key": "ins-in-notread-" + f.id },
    h("summary", { "data-key": "ins-in-fix-" + f.id }, icon("settings"), "Fix"),
    r.why ? h("p", { class: "small" }, r.why) : null,
    (r.fix || []).length ? h("ol", { class: "small" }, r.fix.map((s) => h("li", null, s))) : null,
    r.ask ? h("div", { class: "small" }, h("b", null, "Send to the agent" + (f.machine ? " on " + f.machine : "") + ": "),
      h("pre", { class: "insin-pre" }, typeof r.ask === "string" ? r.ask : (r.ask.text || JSON.stringify(r.ask, null, 1))),
      h("a", { href: "#/asks", class: "more-link" }, "Open Asks to send it")) : null);
}

// -- items --------------------------------------------------------------------------------------------------

function itemsBlock(st) {
  const shown = st.data.items.filter((i) => (st.filter === "duplicate" ? i.state === "unvetted" && i.likely_duplicate_of : i.state === st.filter));
  const seg = segmented("ins-in-filter", FILTERS, st.filter, (v) => { st.filter = v; st.ticked.clear(); draw(st); },
    { label: "Show", control: "insights_in" });
  const list = shown.length ? h("ul", { class: "insin-items", "data-key": "ins-in-items" }, shown.map((i) => itemRow(st, i)))
    : h("p", { class: "muted small", "data-key": "ins-in-items" }, st.filter === "unvetted"
      ? emptyWhat("insights_in_vetted") + " " + emptyHow("insights_in_vetted") : "Nothing here.");
  return h("div", { class: "insin-itemsbox" }, seg, list);
}

function sourceLine(st, i) {
  const s = i.source || {};
  const bits = [];
  if (s.tool) bits.push("from " + s.tool);
  if (s.author) bits.push("by " + s.author);
  if (i.at) bits.push(ago(i.at));
  const line = h("span", { class: "muted small insin-src" }, bits.join(", ") + " · " + ((st.data.feed_labels || {})[i.feed] || i.feed));
  if (s.url && /^https?:\/\//.test(s.url)) line.append(" · ", h("a", { href: s.url, rel: "noopener noreferrer", target: "_blank" }, "source"));
  return line;
}

function itemRow(st, i) {
  const tick = h("input", { type: "checkbox", "aria-label": "Choose " + i.id, checked: st.ticked.has(i.id) || null,
    disabled: i.state !== "unvetted" || null });
  tick.addEventListener("change", () => { if (tick.checked) st.ticked.add(i.id); else st.ticked.delete(i.id); syncBatch(st); });
  const title = h("button", { type: "button", class: "linkish insin-title" }, i.title);
  title.addEventListener("click", () => drawer(st, i));
  const cardChip = i.card ? chip(i.card.state === "applied" ? "good" : "info", "file-check", i.card.id + " · " + i.card.said) : null;
  return h("li", { class: "insin-item", "data-key": "ins-in-item-" + i.id }, tick,
    h("div", { class: "insin-item-b" },
      h("div", null, chip("neutral", null, i.kind || "note"), " ", title,
        i.likely_duplicate_of ? chip("warning", "copy", "likely duplicate of " + i.likely_duplicate_of, { "data-key": "ins-in-dup-" + i.id }) : null,
        i.changed_since_accepted ? chip("warning", "edit", "changed since accepted") : null, cardChip),
      h("p", { class: "small insin-text" }, String(i.text || "").slice(0, 200)), sourceLine(st, i)));
}

function drawer(st, i) {
  openDrawer({ title: i.title, icon: "inbox", sub: i.id + " · " + i.state, what: "An insight from elsewhere",
    body: h("div", { class: "insin-drawer" }, h("p", { class: "insin-text" }, i.text),
      i.also_from && i.also_from.length ? h("p", { class: "small" }, "Also from: " + i.also_from.map((a) => a.feed || a).join(", ")) : null,
      i.revisions ? h("p", { class: "small" }, "Revisions: " + i.revisions) : null,
      i.dismissed ? h("p", { class: "small" }, "Dismissed: " + i.dismissed.reason + (i.dismissed.note ? ", " + i.dismissed.note : "")) : null,
      i.unrouted ? h("p", { class: "small" }, "Unrouted: " + i.unrouted) : null) });
}

// -- the batch bar: one signature for the whole batch -----------------------------------------------------------

function batchBar(st) {
  const reason = h("select", { "aria-label": "Why dismiss" }, REASONS.map(([v, l]) => h("option", { value: v }, l)));
  const note = h("input", { type: "text", maxlength: "300", placeholder: "Note (optional)", "aria-label": "Note" });
  const ids = () => Array.from(st.ticked);
  const tools = [];
  if (!platform(st.pid)) {
    tools.push(button("Accept as changes", { icon: "check", kind: "primary", "data-control": "insights_in_accept", key: "ins-in-accept",
      onclick: (e) => write(st, e, "/api/projects/" + enc(st.pid) + "/insights-in/accept", { ids: ids(), as: "change" }) }));
    tools.push(button("Accept as questions", { icon: "message-square", "data-control": "insights_in_accept", key: "ins-in-accept-q",
      onclick: (e) => write(st, e, "/api/projects/" + enc(st.pid) + "/insights-in/accept", { ids: ids(), as: "question" }) }));
  } else {
    const to = h("select", { "aria-label": "Send to project" }, (S.projects || []).filter((p) => !String(p.id).startsWith("_"))
      .map((p) => h("option", { value: p.id }, p.title || p.id)));
    tools.push(to, button("Send to project", { icon: "send", "data-control": "insights_in_route", key: "ins-in-route",
      onclick: (e) => write(st, e, "/api/insights-in/route", { ids: ids(), project: to.value }) }));
  }
  tools.push(reason, note, button("Dismiss", { icon: "x", "data-control": "insights_in_dismiss", key: "ins-in-dismiss",
    onclick: (e) => write(st, e, "/api/insights-in/dismiss", Object.assign({ ids: ids(), reason: reason.value, note: note.value }, where(st.pid))) }));
  st.bar = h("div", { class: "insin-batch", "data-key": "ins-in-batch", hidden: st.ticked.size ? null : true, role: "region",
    "aria-label": "Chosen insights" }, h("span", { class: "insin-count" }, plural(st.ticked.size, "chosen", "chosen")), tools);
  return st.bar;
}

function syncBatch(st) {
  if (!st.bar) return;
  st.bar.hidden = !st.ticked.size;
  const n = st.bar.querySelector(".insin-count");
  if (n) n.textContent = plural(st.ticked.size, "chosen", "chosen");
}

// -- writes ---------------------------------------------------------------------------------------------------

async function write(st, e, url, body) {
  if (!needPerson()) return;
  const btn = e && e.currentTarget;
  await act(btn ? btn.parentElement : null, async () => {
    const out = await api("POST", url, Object.assign({}, body, signed()));
    say(said(out), out && out.state === "not_read_now" ? "warning" : "good");
    st.ticked.clear();
    await load(st);
  });
}

function said(out) {
  if (!out) return "Done.";
  if (out.said) return out.said;
  if (out.accepted) return "Accepted " + plural(out.accepted.length, "insight") + " as " + out.accepted.map((a) => a.card).join(", ") + ".";
  if (out.dismissed) return "Dismissed " + plural(out.dismissed.length, "insight") + ".";
  if (out.counts) return "Read: " + (out.counts.new || 0) + " new, " + (out.counts.updated || 0) + " updated.";
  return "Done.";
}

async function makeToken(st, e, f) {
  if (!needPerson()) return;
  const out = await act(e.currentTarget.parentElement, () => api("POST", "/api/insight-feeds/" + f.id + "/token",
    Object.assign({}, where(st.pid), signed())));
  if (!out) return;
  tokenOnce(out);
  load(st).catch(() => {});
}

// The token, shown once: closing the dialog removes it from the page.
function tokenOnce(out) {
  const copy = (text) => button("Copy", { icon: "copy", kind: "ghost", onclick: () => {
    if (navigator.clipboard) navigator.clipboard.writeText(text).then(() => say("Copied.", "good"), () => {});
  } });
  const close = button("Close", { kind: "primary", key: "ins-in-token-close" });
  const dlg = h("dialog", { class: "insin-once", "data-key": "ins-in-token-once", "aria-label": "Push token" },
    h("h3", null, icon("key"), " Push token " + out.id),
    h("p", null, h("b", null, "It will not be shown again."), " It expires " + String(out.expires || "").slice(0, 10) + "."),
    out.local_only ? h("p", { class: "small" }, "It works on this machine only: start the cockpit with --public-origin to receive pushes from elsewhere.") : null,
    h("div", { class: "insin-tok" }, h("code", null, out.token), copy(out.token)),
    (out.how || []).map((line) => h("div", { class: "insin-tok" }, h("pre", { class: "insin-pre" }, line), copy(line))), close);
  close.addEventListener("click", () => dlg.close());
  dlg.addEventListener("close", () => dlg.remove());
  document.body.append(dlg);
  dlg.showModal();
}

// -- add a source, paste --------------------------------------------------------------------------------------

function field(name, label, attrs) {
  const input = h("input", Object.assign({ type: "text", name, "aria-label": label, placeholder: label }, attrs || {}));
  return h("label", { class: "insin-field", "data-for": name }, h("span", { class: "small" }, label), input);
}

function addSource(st) {
  const kind = h("select", { name: "kind", "aria-label": "Kind of source" }, [["folder", "A folder on this machine"],
    ["machine", "A folder on a listed machine"], ["git", "A git repository"], ["https", "Another tool's address"],
    ["push", "A tool pushes with a token"]].map(([v, l]) => h("option", { value: v }, l)));
  const fields = [field("label", "Name"), field("path", "Folder"), field("machine", "Machine"), field("address", "Repository address"),
    field("ref", "Branch"), field("url", "https address"),
    field("token_env", "Token's environment variable (RIHMA_FEED_...)")];
  const shown = { folder: ["label", "path"], machine: ["label", "machine", "path"], git: ["label", "address", "ref", "path"],
    https: ["label", "url", "token_env"], push: ["label"] };
  const sync = () => fields.forEach((f) => { f.hidden = !shown[kind.value].includes(f.dataset.for); });
  kind.addEventListener("change", sync);
  sync();
  const go = button("Add and read", { icon: "plus", kind: "primary", "data-control": "insights_in_feed_add", key: "ins-in-add",
    onclick: (e) => {
      const body = Object.assign({ kind: kind.value }, where(st.pid));
      fields.forEach((f) => { const v = f.querySelector("input").value.trim(); if (!f.hidden && v) body[f.dataset.for] = v; });
      write(st, e, "/api/insight-feeds", body);
    } });
  return h("details", { class: "insin-fold", "data-key": "ins-in-addsource" },
    h("summary", { "data-control": "insights_in_feed_add" }, icon("plus"), "Add a source"),
    h("div", { class: "insin-form" }, h("label", { class: "insin-field" }, h("span", { class: "small" }, "Kind"), kind), fields, go));
}

function pasteFold(st) {
  if (platform(st.pid)) return null;
  const text = h("textarea", { rows: "6", "aria-label": "Insight to import", maxlength: "65536",
    placeholder: "---\ntitle: Cache the price list\nkind: idea\n---\nWhy it matters…" });
  const go = button("Import", { icon: "upload", kind: "primary", "data-control": "insights_in_paste", key: "ins-in-import",
    onclick: (e) => write(st, e, "/api/projects/" + enc(st.pid) + "/insights-in/paste", { text: text.value }) });
  return h("details", { class: "insin-fold", "data-key": "ins-in-paste" },
    h("summary", { "data-control": "insights_in_paste" }, icon("edit"), "Paste an insight"),
    h("div", { class: "insin-form" }, text, go));
}
