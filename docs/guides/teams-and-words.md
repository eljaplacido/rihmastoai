# Teams, Rihmasto's words and what applies where

A project belongs to a team, and a team's words reach its projects
([D-0027](../../decisions/D-0027-teams-and-semantics.md) and
[D-0028](../../decisions/D-0028-teams-and-semantics.md), FR-TM1 to FR-TM7). Working alone, you meet none of it:
Rihmasto made a team of one for you, named after you, and there is nothing to set up.

## Teams

- A **team** has a name and members (people, as the rest of Rihmasto names them). A project is in exactly one team;
  a team has many projects.
- **Working alone** you are a team of one, made automatically. Settings > Teams says so in a line. When a second
  person is added (Settings > People and access, or `rihmasto access team`), the same team simply has more members:
  nothing moves, nothing is rewritten, nothing is locked in.
- **Every project** made before teams, and every new one, is in the automatic team until a person moves it.
- **IT defines a team** (Settings > Teams: name, members). **IT or the project's owner moves a project** to another
  team, from Settings > Teams or from the project's settings (the Team field). Each change shows a **preview** first,
  is **signed**, goes in the **ledger**, and an **Undo** puts the earlier record back exactly (the undone change stays
  in the record).
- A team's **name** is unique (whatever the case or the spacing), holds a letter or a digit and is not another team's id.
  Members are a list of names, and a team does not take a person out of the home: you remove someone in Settings >
  People and access (deactivate), not in a team. Once there is a second person the automatic team reads "Our team"
  until someone renames it.
- A **preview** asks for the same role as the change it previews, and a refusal says in plain words who may. A move's
  preview names each word that would read differently in the team the project joins, and how many records read differently.
- **Undoing a team's creation** is refused while it holds projects or has words of its own: the message names them and says
  what to do first (move the projects, give the words back), so nothing is silently moved or lost. Rihmasto's own records
  (Rihmasto itself) are in no team.
- A team record may carry an empty optional `unit` field, so that business units added later migrate nothing. It is
  neither built nor shown. There is no enterprise or business-unit level, and none for an individual.

Ask Rihma does the same by rule: "which team is this project in?", "who is in my team?", "create a team called
Platform", "move this project to the platform team". A creation and a move are proposed; you confirm them, signed.
On the command line:

```text
rihmasto teams list
rihmasto teams which <project>
rihmasto teams create Platform --member "Cleo Example" --person "Aino Example" --persona it
rihmasto teams set <team> --add "Dee Example" --person ... --persona it
rihmasto teams move <project> <team> --reason "they run it" --person ... --persona it
rihmasto teams undo --project <project> --person ... --persona it
```

## A team's own settings

Once there is more than one team or person, a team may set three things for all of its projects (decision D-0029,
FR-TM8). Settings > Teams has a **Team settings** card with a team chooser:

- **Enforcement levels** per environment and check family (off, advise, require review, enforce), or a preset, and who
  reviews each family. A change of a team's project that enters production is held, reviewed or noted by the team's level.
- **The model per role** for the work its projects ask: the builder and the verifier of its cells, and Ask Rihma's
  assistant. A team picks among the models this machine already knows (a new one is added in Models setup first); the
  verifier stays another model family than the builder. Intake, holdouts and the factory's own work keep this machine's
  models, and What applies where says so. A change (or its undo) compiles the surface again on main of each of the
  team's projects that already has a repository, made or adopted, and the reply names each one; a project moved into or
  out of the team is compiled again too, and one adopted into it is compiled with the team's models.
- **The default paved road** per environment (preview, demo, staging, production), among the roads IT configured. A
  project that names its own road keeps it.

Each value says where it comes from: **from the team**, **all teams**, or the **shipped default**, and the card names the
team's projects that set something themselves (**overrides the team**): a project's own setting always wins. The order is
always project, then team, then all teams, then the shipped default. In a team only IT changes a team's settings;
working alone you hold every role, so the change applies at once after its preview. Each change shows a preview first,
is signed, is in the factory's ledger with the value before, and Undo puts the earlier settings back exactly. Loosening a
level needs a reason. Standing approval rules stay one for every team.

A person working alone with one team sees none of this: their settings are set for all their projects (Settings >
Enforcement, Models setup, Paved roads).

Ask Rihma does the same by rule: "set team Platform to enforce in prod", "use the strict preset for team Platform", "use
glm-5.3 for the builder in team Platform", "set team Platform's road for production to cloud-run", "which model does team
Platform use?", "what does our team set?", "undo the last team settings change". A change is proposed with the preview's
lines; you confirm it, signed.

The **Team settings** card has its own place on Settings, right after the Teams card (FR-TSL1); working alone it is
not drawn. From a terminal (FR-TCL1):

```
rihmasto teams settings Platform                       each value with its scope, and the projects that override it
rihmasto teams settings-preview Platform --file platform.json --persona it      the lines; nothing recorded
rihmasto teams settings-set Platform --file platform.json --reason "pilot" --person "Aino Example" --persona it
rihmasto teams settings-undo Platform --person "Aino Example" --persona it      the earlier settings back exactly
```

The file holds what the card sends: `enforcement` (levels, reviewers, preset), `models` (role to `model@endpoint` or
`inherit`) and `roads` (environment to road or `inherit`). The address others use to open this cockpit (Settings >
Remote access) has the same commands: `rihmasto address show`, `rihmasto address set https://cockpit.example.org
--person ... --persona it` (an empty value removes it; http or an inner IP is refused) and `rihmasto address test`
(fetched once from this machine; nothing recorded).

## Rihmasto's own words

Rihmasto has words of its own for what it keeps: a *Request*, a *Requirement*, a *Criterion*, a *Task*, the links
between them (*has criterion*) and the details a record carries. They are the **shipped default**
(`kernel/ontology.json`). A team may say them differently for all its projects, and a project differently again. The
word in force is the project's, else the team's, else the shipped one.

For each term a team or a project can:

- **rename or describe** it (a team that says *story* for *requirement*);
- add **synonyms**: Ask Rihma then finds the term by them, so "where are the stories?" reaches the requirements;
- **hide** it (it leaves the Knowledge graph's legend and views);
- add a **custom term** that means an existing kind of record: another word for it.

The word in force is used wherever the kind is named: the Knowledge graph's labels, legend and issue lines, the glossary
words, Ask Rihma's answers from the map, the epic and requirement wording, and, in the browser, over what a view draws (a
capsule's count, a spec page's heading, the board's filter). What people wrote (a title, a brief) and the Vocabulary views,
which show both words side by side, are left as they are. A kind you **hide** leaves the Knowledge graph before anything is
counted, so the counts, the issues and a focus agree with what is drawn; the warnings that still hold on the hidden records
are said and counted, not lost, and the preview of hiding says how many. The graph across projects says which words it reads
in and which projects say some differently.

**Old records are included.** A redefinition changes how records are **read and labelled**, never the records:
nothing stored is rewritten, and old records read through the same words as new ones. The ledger keeps what each term
meant and since when; a term's detail says "as defined on <date>" with who and why.

- **Before saving**, a preview says how many records, nodes and views would read differently.
- **Who may change it:** a team's words, IT; a project's own, IT or the project's owner. Working alone you hold every
  role, so there is no approval step: it applies at once, after the preview, and **Undo** gives the earlier reading
  back exactly.
- **Where:** Settings > Vocabulary for the team, and a project's **Vocabulary** view (Govern) for the project. Each term shows
  the shipped meaning, the team's, the project's and which is in force, with its scope as a chip: this project, this
  team or the shipped default.

```text
rihmasto vocab show --project <project>
rihmasto vocab preview --project <project> --term kind:requirement --label Story
rihmasto vocab set --team <team> --term kind:requirement --label Story --reason "we write stories" --person ... --persona it
rihmasto vocab undo --team <team> --person ... --persona it
```

Ask Rihma: "call a requirement a story", "say check instead of criterion in this project", "hide the comment term",
"add the synonym brief for request", "add a term brief that means request", "undo the last change of words". The team's
words by default; "in this project" keeps it to the project.

## What applies where

Every setting says its scope: **this project**, **all teams** (one setting the whole home shares: structure policy,
enforcement levels, IT checks, modules, runners, roads, models, people), **this team** (its words, who is in it, and its
own enforcement levels, models per role and default roads) or the **shipped default**. A home of one person says **all projects** and **your words**, and keeps the list closed. One
table (`kernel/scope_table.py`) lists every setting surface with the scopes it may be set at, and each reads its current
value source from the store it is kept in (`kernel/scope_sources.py`): **this project's own**, **set for all teams**, **from
the team**, **shipped default**, or **nothing set here yet** for what exists only where somebody made it (an embed, an
observer link, an automation, an eval). Without a project chosen, a surface made on each project says so. Settings > Where each
setting applies, and the end of a project's Vocabulary view, render it with a link to change it. A test fails if a control on
Settings has no entry in the table.

Ask Rihma answers "where is this set?" ("where is the enforcement level set?") by rule, and `rihmasto scope show
[--project <project>]` prints the table.
