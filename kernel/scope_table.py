"""What applies where (D-0027, FR-TM3): for every setting or configuration surface, the scopes it can be set at, and
for a project where its value comes from right now.

The owner (2026-11-27): "Every setting and term shows its scope: this project, this team, or the shipped default." The
one table is ``SURFACES``. Each surface says the scopes it may be set at (``default`` is what Rihmasto ships,
``home`` one setting every team shares, ``team`` a team's own words or settings, ``project`` one project's own,
``personal`` a person's own look), the controls of
the cockpit's map (cockpit/ui_map.json) it covers, where to change it at each scope, and how to read its present value
source. ``rows`` renders it for a project, or for the team; a test iterates the map's controls on Settings and fails for
one that no surface covers. Ask Rihma answers "where is this set?" from the same rows (kernel/teams_chat.py).

A surface is set for the whole home (``home``: every team in it shares one value, so it is never called a team's), or
per project, or per team (the words, who is in a team, and since D-0029 the enforcement levels, the models per role
and the default roads: ``TEAM_LINKS`` says where a team sets them; a home of one person with one team has no team
row, FR-TM7). Each reads its value source from the store it is kept in (kernel/scope_sources.py). Nothing here
changes a setting: a link says where.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from kernel import scope_sources

SCOPE_WORD = {"default": "Shipped default", "home": "All teams", "team": "This team", "project": "This project",
              "personal": "You"}
SOLO_SCOPE_WORD = {**SCOPE_WORD, "home": "All projects", "team": "Your words"}      # one person: no team to speak of
SOURCE_WORD = {"project": "this project's own", "home": "set for all teams", "team": "from the team",
               "default": "shipped default", "none": "nothing set here yet", "per_project": "made on each project",
               "personal": "your own, in this browser"}
SOLO_SOURCE_WORD = {**SOURCE_WORD, "home": "set for all your projects", "team": "from your words"}
TOP_ROUTES = {"settings": "#/settings", "connections": "#/connections", "share": "#/share",
              "automations_all": "#/automations", "health_all": "#/health"}      # the pages outside a project
Reader = Callable[[Any, Any], str]
_fixed = lambda scope: (lambda factory, project: scope)       # noqa: E731  (a surface that is only ever one scope)


# (id, label, scopes it may be set at, the map's controls it covers, change it for the team, change it for a project,
#  how its present value source is read: kernel/scope_sources.py)
Link = tuple[str, str] | None          # (page or project view, control)
S = scope_sources
SURFACES: list[tuple[str, str, tuple[str, ...], tuple[str, ...], Link, Link, Reader]] = [
    ("structure", "Rihmasto's structure: how much of its own way to ask for", ("default", "home", "project"),
     ("structure_policy", "structure_preview"), ("settings", "structure_policy"), ("align", "structure_policy"),
     S.structure),
    ("enforcement", "Enforcement levels per environment and who reviews", ("default", "home", "team", "project"),
     ("enforcement_platform", "enforcement_preview", "enforcement_levels"), ("settings", "enforcement_platform"),
     ("enforcement", "enforcement_levels"), S.enforcement),
    ("harness", "Gnomon's enforcement and what each harness enforces", ("default", "home", "project"),
     ("harness_effects", "enforcement_set"), ("settings", "harness_effects"), ("who", "enforcement_set"), S.harness),
    ("itops", "IT checks and check sets", ("default", "home", "project"), ("itops_defaults", "itops_set"),
     ("connections", "itops_defaults"), ("itops", "itops_set"), S.itops),
    ("modules", "Modules in use", ("default", "home", "project"), ("modules",), ("settings", "modules"),
     ("settings", "modules"), S.modules),
    ("runners", "Cell runners", ("default", "home", "project"), ("runners_open", "runners_set", "project_runner"),
     ("settings", "runners_open"), ("overview", "project_runner"), S.runners),
    ("roads", "Paved roads and connectors", ("default", "home", "team", "project"),
     ("paved_roads", "configure_gcp_road", "drive_connector"), ("settings", "paved_roads"), ("releases", "choose_road"),
     S.roads),
    ("models", "AI models per role", ("default", "home", "team"), ("models_open",), ("settings", "models_open"), None,
     S.models),
    ("gnomon", "Gnomon: the release installed and the latest one", ("default", "home"), ("gnomon_latest_check",),
     ("settings", "gnomon_latest_check"), None, S.gnomon),      # platform-wide, read from its releases (FR-TM3)
    ("people", "People, personas and sign-in", ("default", "home"),
     ("people_access", "people_mode", "people_name", "people_add_user", "people_invite", "people_deactivate",
      "people_map_group", "people_role", "people_views", "people_idp", "people_keys", "people_test_token",
      "people_delegate_agent", "people_agents"), ("settings", "people_access"), None, S.people),
    ("folders", "Folders the cockpit may read", ("default", "home"),
     ("allow_folder", "allow_folder_add", "allow_folder_remove"), ("settings", "allow_folder"), None, S.folders),
    ("observability", "Agent observability source", ("default", "home"), ("agent_observability_settings",),
     ("settings", "agent_observability_settings"), None, S.observability),
    ("embeds", "Embeds: a chat window for a website", ("project", "home"), ("create_embed", "revoke_embed"),
     ("settings", "create_embed"), ("settings", "create_embed"), S.embeds),
    ("observer", "Observer links", ("project", "home"), ("observe_link", "observe_revoke"), ("share", "observe_link"),
     ("share", "observe_link"), S.observer),
    ("automations", "Automations", ("project", "home"), ("automations_open", "automations_new"),
     ("automations_all", "automations_new"), ("automations", "automations_new"), S.automations),
    ("evals", "Evals and what they check", ("project",), ("evals_run", "evals_all"), ("health_all", "evals_all"),
     ("checks", "evals_run"), S.evals),
    ("vocabulary", "Vocabulary: Rihmasto's own words", ("default", "team", "project"),
     ("vocab_team", "vocab_project", "vocab_preview", "vocab_undo"), ("settings", "vocab_team"),
     ("vocabulary", "vocab_project"), S.vocabulary),
    ("teams", "Teams and the team a project is in", ("default", "team", "project"),
     ("teams_page", "teams_set", "teams_preview", "teams_undo", "teams_move", "team_settings", "team_settings_set",
      "team_settings_undo"), ("settings", "teams_page"),
     ("overview", "teams_move"), S.teams_row),
    ("machines", "Machines your agents are on", ("default", "home"),
     ("machines_page", "machine_add", "machine_remove", "reach_test"), ("settings", "machines_page"), None, S.machines),
    ("address", "Address others use to open the cockpit", ("default", "home"),
     ("reach_address", "reach_address_set", "reach_address_test"), ("settings", "reach_address"), None, S.address),
    ("asks", "Asks to agents on other machines", ("project",), ("ask_put",), None, ("agents", "ask_put"), S.asks),
    ("appearance", "Appearance: mode, accent, density", ("default", "personal"), ("theme", "density"), None, None,
     _fixed("personal")),
    ("about", "About and help", ("default",), ("about_help",), ("settings", "about_help"), None, _fixed("default")),
    ("scope", "What applies where", ("default",), ("scope_view", "scope_reach"), ("settings", "scope_view"), None,
     _fixed("default")),
]
# Each build area adds its rows in its own block: SURFACES.append((...)) and TOP_ROUTES.update({...}).
# >>> mch: projects on several machines (FR-MCH1, FR-MCH2)
SURFACES.append(("official_copy", "Where a project's official copy lives and is read from", ("default", "project"),
                 ("copy_card", "copy_set", "copy_read", "copy_check", "copy_history"), None,
                 ("overview", "copy_set"), S.official_copy))
# <<< mch

# >>> dev: development as it happens (FR-DEV3, FR-DEV4, FR-OBS2)
SURFACES.append(("devlive_reading", "Reading development on other machines", ("default", "home"),
                 ("devlive_reading", "devlive_pull", "devlive_forget", "devlive_import"),
                 ("devlive_all", "devlive_reading"), None, S.devlive_reading))
SURFACES.append(("devlive_tokens", "Relay tokens: machines that report to this cockpit", ("default", "home"),
                 ("devlive_token_new", "devlive_token_revoke", "devlive_intake_help"),
                 ("devlive_all", "devlive_token_new"), None, S.devlive_tokens))
SURFACES.append(("devlive_folders", "This project's folders on other machines", ("project",), ("devlive_folder",),
                 None, ("devlive", "devlive_folder"), S.devlive_folders))
TOP_ROUTES.update({"devlive_all": "#/devlive"})
# <<< dev

# >>> run: following existing deployments (FR-DPL1..3)
SURFACES.append(("deployments", "Deployments Rihmasto follows", ("project",),
                 ("deploy_list", "deploy_follow", "deploy_unfollow", "deploy_check", "deploy_changes",
                  "deploy_suggest"), None, ("destinations", "deploy_follow"), S.deployments))
# <<< run

# >>> cld: cloud and remote agents' outputs (FR-CLD1, FR-CLD2)
SURFACES.append(("cloud_agents", "Cloud and remote agents: who counts as an agent", ("default", "home", "project"),
                 ("cloud_identities", "cloud_identity_add", "cloud_identity_remove", "cloud_identity_ignore"),
                 ("agents_all", "cloud_identities"), ("cloud", "cloud_identities"), S.cloud_agents))
TOP_ROUTES.update({"agents_all": "#/agents"})
# <<< cld

# >>> ins: insights from elsewhere (FR-INS3, FR-INS4)
SURFACES.append(("insight_feeds", "Insights from elsewhere: feeds and push tokens", ("home", "project"),
                 ("insights_in_feed_add", "insights_in_feed_read", "insights_in_feed_stop", "insights_in_token",
                  "insights_in_token_revoke"), ("insights_all", "insights_in"), ("insights", "insights_in"),
                 S.insight_feeds))
TOP_ROUTES.update({"insights_all": "#/insights"})
# <<< ins

# >>> rev: agent reviews and the brief's test command (FR-ARV1, FR-ARV2, FR-BTC1)
SURFACES.append(("agent_reviews", "Agent reviews and audits", ("default", "project"), (
    "agent_review_start", "agent_review_from_change", "agent_review_report", "agent_review_accept",
    "agent_review_dismiss", "agent_review_withdraw"), None, ("agent_reviews", "agent_review_start"), S.agent_reviews))
# <<< rev

# >>> conn: Test connection everywhere (FR-RCH2, FR-RCH3)
# Test connection sits on Settings, Machines beside reach_test: the machines surface covers it (a test sets nothing).
SURFACES[:] = [s[:3] + (s[3] + ("conn_test",),) + s[4:] if s[0] == "machines" else s for s in SURFACES]
# <<< conn

# >>> w5-agent-delivery-asks: asks inbox tokens and remote nudge pull tokens (FR-XAG2, FR-RMN1)
def _delivery_tokens(kind: str) -> Reader:
    def read(factory: Any, project: Any) -> str:
        from kernel import scoped_tokens

        live = [t for t in scoped_tokens.listed(factory, kind) if t.get("state") == "live"]
        mine = project is not None and any(project.pid in ((t.get("scope") or {}).get("projects") or []) for t in live)
        home = any("*" in ((t.get("scope") or {}).get("projects") or []) for t in live)
        return S._only_here(project, mine, home=home)
    return read


SURFACES.append(("ask_inbox", "Agent inboxes: automatic delivery of asks", ("home", "project"),
                 ("ask_inbox_new", "ask_inbox_copy", "ask_inbox_revoke", "ask_inbox_poller"),
                 ("settings", "ask_inbox_new"), ("agents", "ask_inbox_new"), _delivery_tokens("ask_inbox")))
SURFACES.append(("nudge_pull", "Remote nudge pull tokens for agents on other machines", ("home", "project"),
                 ("swarm_pull_token_new", "swarm_pull_token_revoke", "swarm_pull_token_copy"),
                 ("settings", "swarm_pull_token_new"), ("swarm", "swarm_pull_token_new"),
                 _delivery_tokens("nudge_pull")))
# <<< w5-agent-delivery-asks
# >>> pru: readiness, what each project should have (FR-RDY1-AC-4)
SURFACES.append(("readiness", "Readiness: what a project should have in tests, CI, deploy, docs, security, structure",
                 ("default", "home", "project"), ("readiness_expect", "readiness_undo"),
                 ("projects", "readiness_expect"), ("overview", "readiness_expect"), S.readiness))
TOP_ROUTES.update({"projects": "#/projects"})
# <<< pru
# >>> context-knowledge-graph: what the team told a project's agents (FR-CTX1-AC-9), this project only
SURFACES.append(("context_knowledge", "What the team told the agents", ("project",),
                 ("context_knowledge_add", "context_knowledge_retire", "context_knowledge_check"), None,
                 ("context", "context_knowledge_add"),
                 lambda factory, project: "per_project" if project is None else (
                     "project" if __import__("kernel.context_knowledge", fromlist=["notes"]).notes(project)
                     else "none")))
# <<< context-knowledge-graph
# >>> w5-gft: governance, feedback and teams (FR-RSH1)
SURFACES.append(("research", "External research: the sources (every project), the topics and the weekly schedule",
                 ("default", "home", "project"), ("research_sources", "research_schedule"),
                 ("insights_all", "research_sources"), ("insights", "research_schedule"),
                 lambda factory, project: __import__("kernel.research_auto", fromlist=["scope_source"]).scope_source(
                     factory, project)))
# <<< w5-gft
# >>> square-signals-tools: Inspired by nature (FR-NAT1), platform-wide reference card
SURFACES.append(("organisms", "Inspired by nature: the mechanisms Rihmasto borrows", ("default",),
                 ("organisms_card",), ("settings", "organisms_card"), None,
                 lambda factory, project: "default"))
# <<< square-signals-tools
# >>> w5-settings: board variant platform default and notification channels (FR-STA2, FR-NOT1)
SURFACES.append(("board_variant", "Board variant: standard or discipline boards (every project or one project)",
                 ("default", "home", "project"), ("board_variant_platform",),
                 ("settings", "board_variant_platform"), ("board", "board_variant"),
                 lambda factory, project: "default"))
SURFACES.append(("notify_channels", "Notification channels: Teams, Slack or webhook for automations",
                 ("home",), ("notify_setup", "notify_test", "notify_switch"),
                 ("settings", "notify_setup"), ("automations", "notify_setup"),
                 lambda factory, project: "home"))
SURFACES.append(("evidence_controls", "Evidence controls: what proves each control on this project",
                 ("project",), ("evidence_control",), None, ("evidence", "evidence_control"),
                 lambda factory, project: "project"))
# <<< w5-settings
COVERED = {c for s in SURFACES for c in s[3]}
# Where a team sets its own value of a surface (D-0029, FR-TM8): Settings > Teams, the team's settings card.
TEAM_LINKS = {sid: {"route": "#/settings", "control": "team_settings"} for sid in ("enforcement", "roads", "models")}
NOTES = {"models": "A team's models reach its projects' builder and verifier lanes and Ask Rihma; intake, holdouts and "
                   "the factory's own work use this machine's routing."}


def covers(control: str) -> str | None:
    """The surface that covers a control of the map, or None."""
    return next((s[0] for s in SURFACES if control in s[3]), None)


def _link(link: Link, project: Any) -> dict[str, str] | None:
    if link is None:
        return None
    page, control = link
    if page in TOP_ROUTES:
        return {"route": TOP_ROUTES[page], "control": control}
    return {"route": f"#/p/{project.pid}/{page}", "control": control} if project is not None else None


def _word(sid: str, scopes: tuple[str, ...], source: str, factory: Any, project: Any, solo: bool) -> str:
    """The value source in words: the surface's own where it says more (the team a project is in), else the table's."""
    if sid == "teams" and project is not None and source == "project":
        from kernel import teams

        return f"this project is in {teams.read(factory, teams.team_of(factory, project))['name']}"
    if source == "project" and "default" not in scopes:
        return "made on this project"
    return (SOLO_SOURCE_WORD if solo else SOURCE_WORD)[source]


def rows(factory: Any, project: Any = None) -> list[dict[str, Any]]:
    """Each surface with its scopes, where its value comes from for ``project`` (the home's reading without one), and
    where to change it. A home of one person says "all projects" where several teams say "all teams"."""
    from kernel import teams

    solo, out = teams.is_solo(factory), []
    words = SOLO_SCOPE_WORD if solo else SCOPE_WORD
    for sid, label, scopes, controls, team_link, proj_link, reader in SURFACES:
        if solo and sid in TEAM_LINKS:      # one person, one team: no team row (FR-TM7)
            scopes = tuple(s for s in scopes if s != "team")
        try:
            source = reader(factory, project)
        except (OSError, ValueError, KeyError):
            source = "default"
        out.append({"id": sid, "label": label, "scopes": list(scopes), "scope_words": [words[s] for s in scopes],
                    "controls": list(controls), "source": source,
                    "source_word": _word(sid, scopes, source, factory, project, solo),
                    "change_for_team": _link(team_link, None), "change_for_project": _link(proj_link, project)
                    if project is not None else None, "set_per_project": "project" in scopes,
                    "change_for_own_team": None if solo else TEAM_LINKS.get(sid), "note": NOTES.get(sid)})
    return out


def describe(factory: Any, project: Any = None) -> dict[str, Any]:
    from kernel import teams

    team = teams.read(factory, teams.team_of(factory, project)) if project is not None else None
    solo = teams.is_solo(factory)
    return {"project": project.pid if project is not None else None, "solo": solo,
            "team": {"id": team["id"], "name": team["name"]} if team else None, "rows": rows(factory, project),
            "scope_words": SOLO_SCOPE_WORD if solo else SCOPE_WORD,
            "source_words": SOLO_SOURCE_WORD if solo else SOURCE_WORD}
