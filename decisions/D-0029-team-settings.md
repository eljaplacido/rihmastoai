---
id: D-0029
decided_by: owner
decided_on: 2026-12-02
kind: principle
status: proposed
amends: D-0028
---

# A team owns its governance, its models and its default roads; standing approval rules stay one for every team

The owner's acceptance list for moving from one person to a team asks for role views, proportional governance and no
lock-in. D-0027 tied every project to one team; D-0028 point 1 then said "only the words (and who is in a team) are a
team's", so two teams sharing a home could not differ in how strictly production is guarded or which model builds their
work. This decision says which settings a team may own. It is **proposed**: the owner confirms it, and the build follows
it (FR-TM8).

1. **What a team may set, for all of its projects.**
   - **Governance**: the enforcement level per environment and check family (off, advise, require review, enforce), or a
     preset, and who reviews each family (kernel/enforcement.py).
   - **Models**: the model per role for the roles a project's own work asks: the builder and the verifier of its cells,
     and Ask Rihma's assistant. A team chooses among the models this machine's routing already knows (a model and an
     endpoint the routing names); it never adds an address or a key. The verifier stays another model family than the
     builder (FR-G6). Intake, holdouts and the factory's own work keep this machine's routing, and the scope table says so.
     A change, its undo, and a project moved between teams with different models compile the surface again on main of
     each project that already has a repository (kernel/team_surface.py); a project adopted into the team gets them too.
   - **Roads**: the default paved road per environment (preview, demo, staging, production), among the roads IT configured.
2. **Resolution is project, then team, then all teams, then the shipped default.** A project's own setting always wins; a
   team's value reaches only the projects that do not set it themselves, and the team's settings card names those that
   override it. Every value says where it comes from: "from the team", "overrides the team", "all teams" or the shipped
   default (kernel/scope_table.py, kernel/scope_sources.py).
3. **Standing approval rules stay home-wide for now.** Batches, presets and the rules that let a gate step aside apply to
   every team alike, so a team cannot quietly loosen what another team relies on. A later decision may move them.
4. **Who changes them.** In a team, IT. A person working alone in solo mode holds every role, so the change applies at
   once after its preview. A home of one person with one team has no team settings and sees no team row (FR-TM7): its
   settings are set for all its projects.
5. **Every change is signed, ledgered and undoable.** The factory's ledger records the value before and after with the
   person and persona; Undo puts the earlier settings back exactly and the change stays in the record. Loosening a level
   needs a reason, as everywhere (FR-ENF2). A team made again with an old id does not inherit an old team's settings.
6. **Both ways.** Settings > Teams has the team's settings card; Ask Rihma answers "set team Platform to enforce in
   prod", "which model does team Platform use?" and "where is this set?" by rule, with a proposal the person confirms.

**Kept as it is.** Structure policy, modules, IT checks, runners, people and the folders the cockpit reads stay one per
home (D-0028 point 1). There is still no level above a team.

**Requirements.** FR-TM8 in `contract/contract.json`. Code: kernel/team_settings.py, kernel/team_settings_view.py,
kernel/team_settings_chat.py, cockpit/team_settings_routes.py, cockpit/static/team_settings.js.
