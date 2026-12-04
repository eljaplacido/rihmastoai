/* Every agent in one card (FR-SWV1-AC-2, FR-SWV1-AC-7, FR-SWV1-AC-9): the roster merged with the lanes.

     agentsCard(pid, v, again, A, o)   one card (data-id sw-agents), one row per agent grouped by band on the shared
                                       time axis with the now rule (timelanes.js). A coding session's row leads with
                                       its state, what it does or its title, its heartbeat age from the hook ("heard 3
                                       min ago", or "no hook heard: not connected"), its open to-dos, its context, its
                                       reach, its cost in the window (not measured is said, never $0), and Nudge or
                                       Connect it and Open. An agent that cannot be heard keeps a hatched lane saying
                                       when it was last seen; older sessions keep theirs with Open session. Nudge and
                                       hand-off arrows run between People and the session that took them, and the
                                       legend names both. Above the lanes, each idle session with open to-dos says how
                                       to wake it, with Nudge prefilled (v.idle; nothing is sent until the person
                                       presses Send).
     o: {title, id, none}              a group's own title (the goal view draws one card per goal)

   Classes only (swarm.css). */

import { h, icon, chip, button, plural } from "./core.js";
import { meter } from "./charts.js";

function costWord(c) {
  if (!c) return null;
  if (c.measured) return h("span", { class: "sw-cost" }, "$" + Number(c.usd || 0).toFixed(2) + (c.partial ? " (partial)" : ""));
  return h("span", { class: "sw-cost nm", tip: c.why || "not measured" }, "cost not measured");
}

function lead(pid, l, again, A) {
  const reach = l.reach || {};
  const ctx = l.context || {};
  const beat = l.heartbeat || {};
  const now = l.now_doing ? "now " + l.now_doing.tool + (l.now_doing.target ? " " + l.now_doing.target : "") : "";
  const doing = [l.title, now].filter(Boolean).join(" · ");
  const fix = reach.fix && reach.fix.kind === "connect" ? reach.fix : null;
  return h("span", { class: "sw-lead", "data-key": "sw-lead:" + l.key },
    h("span", { class: "sw-lead-1" }, chip(A.STATE_TONE[l.state] || "neutral", null, A.STATE_WORD[l.state] || l.state || ""),
      A.heldChip ? A.heldChip(l) : null,
      h("span", { class: "sw-beat" + (beat.heard_at ? "" : " none") }, icon("pulse"), " " + (beat.said || "no hook heard: not connected")),
      l.todos_open ? h("span", { class: "muted" }, plural(l.todos_open, "to-do") + " open") : null),
    doing ? h("span", { class: "sw-lead-2 mono", "data-ud": "" }, doing) : null,
    h("span", { class: "sw-lead-3" }, ctx.pct ? meter(ctx.pct, 100) : null, ctx.tokens ? h("span", { class: "muted" }, Number(ctx.tokens).toLocaleString("en-US") + " tok" + (ctx.pct ? " (" + ctx.pct + "%)" : "")) : null,
      chip(reach.tone || "neutral", "signal", reach.word || ""), costWord(l.cost)),
    h("span", { class: "btns sw-lead-act" }, A.nudgeButton(pid, l, again), fix ? A.fixButton(pid, fix, l, again) : null,
      A.setupButton ? A.setupButton(pid, l, again) : null,
      button("Open", { icon: "eye", kind: "small quiet", key: "sw-open:" + l.key, control: "swarm_drawer", aria: "Open " + A.laneWord(l.label) + " in depth", onclick: () => A.openLane(pid, l.key, again) })));
}

function ghostLead(pid, l, again, A) {
  const seen = l.seen || {};
  const setup = A.setupButton ? A.setupButton(pid, l, again) : null;
  return h("span", { class: "sw-lead" }, h("span", { class: "sw-lead-1" },
    chip(l.state === "waiting_first" ? "info" : "neutral", "pulse", seen.said || (l.off || {}).note || "not connected"), setup));
}

function idleLines(pid, v, again, A) {
  const idle = v.idle || [];
  if (!idle.length) return null;
  return h("ul", { class: "plain sw-idle-list", "aria-label": "Idle sessions with open to-dos" }, idle.map((i) => h("li", { class: "sw-idle", "data-key": "sw-idle:" + i.key },
    icon("pause"), h("span", { "data-ud": "" }, " " + i.said + " "),
    button("Nudge", { icon: "send", kind: "small", key: "sw-idle-nudge:" + i.key, control: "swarm_nudge",
      onclick: () => A.openNudge(pid, { to: i.to, session: i.session, label: A.laneWord(i.label), reach: i.reach, kind: "instruct", text: i.prefill }, again) }))));
}

export function agentsCard(pid, v, again, A, o) {
  const opt = o || {};
  const rows = A.laneRows(pid, v, again).map((r) => {
    const l = r.item;
    if (l.band !== "coding" || l.key === "people") return r;
    if (l.session) return Object.assign(r, { lead: lead(pid, l, again, A), height: 96, tail: null });
    if (l.off && l.off.open) {
      r.off = { note: l.off.note, action: button("Open session", { icon: "eye", kind: "small", key: "sw-older-open:" + l.key, onclick: () => A.openLane(pid, l.off.open, again) }) };
    }
    return Object.assign(r, { lead: ghostLead(pid, l, again, A), height: 52 });
  });
  const handoffs = (v.links || []).filter((k) => k.kind === "handoff").length;
  const nudges = (v.links || []).filter((k) => k.kind !== "handoff").length;
  const bands = v.bands.map((b) => ({ key: b.key, label: b.label, keep: b.key === "coding" }));
  const chart = A.timelanes({ from: v.since, to: v.now, now: v.now, rows, bands, links: v.links, table: true,
    label: opt.title || "Every agent, by time", none: opt.none || "Nothing happened on this project in this window: choose 7 or 30 days.",
    legend: [{ tone: "good", label: "working, done or answered" }, { tone: "warning", label: "waiting on you" }, { tone: "serious", label: "stuck or late" },
      { tone: "critical", label: "failed" }, { tone: "neutral", label: "anything else" }],
    onMark: (m, row) => A.onMark(pid, v, m, row, again) });
  const coding = v.lanes.filter((l) => l.band === "coding" && l.session);
  const id = opt.id || "sw-agents";
  const attrs = opt.id ? { class: "card sw-agents sw-goal-card", "data-id": opt.id } : { class: "card sw-agents", "data-id": "sw-agents" };
  return h("section", Object.assign(attrs, { "aria-labelledby": id + "-h" }),
    h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon("bot")), h("h3", { class: "card-t", id: id + "-h" }, opt.title || "Every agent"),
      h("span", { class: "card-tools" }, button("Nudge any agent", { icon: "send", kind: "small", key: "sw-nudge-any", control: "swarm_nudge",
        onclick: () => A.openNudge(pid, { to: "coding-agent", label: "any coding agent", reach: (v.reach || {})["claude-code"] }, again) }))),
    opt.id ? null : idleLines(pid, v, again, A),
    coding.length || opt.id ? null : h("div", { class: "sw-empty" }, h("p", null, "No coding agent session was found in this project's folders (" +
      ((v.folders || []).map((f) => f.path).join(", ") || "none recorded") + ")."),
    h("p", { class: "small muted" }, "Connect Claude Code in its folder and every new session there shows here, hears your nudges and answers in the channel."),
    button("Connect Claude Code", { icon: "plug", kind: "small primary", key: "sw-connect-empty", control: "swarm_connect", onclick: () => A.connect(pid, "claude", again) })),
    chart,
    h("p", { class: "small muted sw-arrows" }, icon("arrow-right"), " Arrows: " + plural(nudges, "nudge") + " delivered or answered, " + plural(handoffs, "hand-off") +
      " from People to the session that took it (dashed while it is not answered)."));
}
