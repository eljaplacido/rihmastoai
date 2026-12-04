/* Webhook sources, in the cockpit (FR-SIG1-AC-16): what was IT's command line only (rihmasto hooks add|bind|remove)
   is done here, signed by IT. Platform-wide: each source may be bound to projects; a "project_signal" source's rings
   are collected on each bound project's Square. A secret is named by its variable, never typed into the page.

   webhookSourcesCard()   the list (anyone reads it); for IT: add one, bind one to a project, remove one
*/
import { S, h, fill, icon, chip, api, card, button, say, signed, needPerson, AuthError } from "./core.js";

async function send(method, path, body) {
  if (!needPerson()) return null;
  try {
    return await api(method, path, Object.assign(body || {}, signed()));
  } catch (e) {
    if (!(e instanceof AuthError)) say(e.message, "warning");
    return null;
  }
}

function products() { return (S.projects || []).filter((p) => !p.factory && !String(p.id).startsWith("_")); }

function projectPick(key, label) {
  return h("select", { class: "inp", "aria-label": label, "data-key": key }, h("option", { value: "" }, label + "…"),
    products().map((p) => h("option", { value: p.id }, p.title || p.id)));
}

function sourceRow(s, it, again) {
  const acts = [];
  if (it && s.state === "active") {
    const to = projectPick("hk-bind-to:" + s.id, "Bind to a project");
    acts.push(to, button("Bind", { icon: "link", kind: "small", key: "hk-bind:" + s.id, "data-control": "hook_source_bind", onclick: async () => {
      if (!to.value) { say("Pick the project first.", "warning"); return; }
      const out = await send("POST", "/api/hooks/sources/" + encodeURIComponent(s.id) + "/bind", { projects: (s.projects || []).concat([to.value]) });
      if (out) { say(s.id + " is bound to " + out.source.projects.join(", ") + ".", "good"); again(); }
    } }));
    acts.push(button("Remove", { icon: "x", kind: "small quiet", key: "hk-remove:" + s.id, "data-control": "hook_source_remove", onclick: async () => {
      const out = await send("POST", "/api/hooks/sources/" + encodeURIComponent(s.id) + "/remove", {});
      if (out) { say(out.said + ".", "good"); again(); }
    } }));
  }
  return h("li", { class: "itd-card", "data-key": "hk:" + s.id },
    h("div", { class: "itd-top" }, h("b", null, s.id), chip(s.state === "active" ? "good" : "neutral", s.state === "active" ? "check-circle" : "pause", s.state)),
    h("p", { class: "small" }, s.scheme + " · becomes " + String(s.becomes).replace(/_/g, " ") + " · secret in ", h("code", null, s.secret_env)),
    h("p", { class: "small muted" }, (s.projects || []).length ? "Bound to " + s.projects.join(", ") : "Bound to no project (the factory's own ledger)",
      " · address ", h("code", null, "/hooks/" + s.id)),
    acts.length ? h("div", { class: "itd-acts" }, acts) : null);
}

function addForm(again) {
  const id = h("input", { class: "inp", "aria-label": "Its id", placeholder: "id, like tracker", "data-key": "hk-add-id" });
  const env = h("input", { class: "inp", "aria-label": "The variable that holds its secret", placeholder: "TRACKER_WEBHOOK_SECRET", "data-key": "hk-add-env" });
  const scheme = h("select", { class: "inp", "aria-label": "Its signature scheme", "data-key": "hk-add-scheme" }, ["standard", "github"].map((x) => h("option", { value: x }, x)));
  const to = projectPick("hk-add-project", "Collect it on a project");
  return h("div", { class: "hk-add", "data-control": "hook_source_add" }, id, scheme, env, to,
    button("Add the webhook source", { icon: "plus", kind: "small primary", key: "hk-add", "data-control": "hook_source_add", onclick: async () => {
      const body = { id: id.value.trim(), scheme: scheme.value, secret_env: env.value.trim(), becomes: to.value ? "project_signal" : "signal" };
      if (to.value) body.bind = [to.value];
      const out = await send("POST", "/api/hooks/sources", body);
      if (out) { say(out.source.id + " is added at " + out.address + "; set " + out.source.secret_env + " where the doorbell runs.", "good"); again(); }
    } }));
}

export function webhookSourcesCard() {
  const box = h("div", { "data-control": "hook_source_add" }, h("p", { class: "muted small", role: "status" }, "Reading the webhook sources…"));
  const again = () => api("GET", "/api/hooks/sources").then((v) => {
    const it = S.persona === "it";
    fill(box, h("p", { class: "small" }, v.said + ". Scope: " + v.scope + "."),
      v.sources.length ? h("ul", { class: "itd-grid" }, v.sources.map((s) => sourceRow(s, it, again))) : h("p", { class: "small muted" }, "No webhook source yet."),
      it ? addForm(again) : h("p", { class: "note small" }, icon("key"), h("span", null, "Adding, binding or removing one is IT's, signed: ask IT, or switch persona if you are IT.")));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "note warning" }, icon("alert"), h("span", null, "Not read: " + e.message))); });
  again();
  return card({ title: "Webhook sources", icon: "bell", id: "cn-hooks", dataId: "cn-hooks",
    info: "Doorbells other systems ring: each verified ring reaches the ledgers of the projects it is bound to, or is collected on their Square. Platform-wide, bound per project." }, box);
}
