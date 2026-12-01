# The Knowledge graph view

Look at a project's records, or every project's at once, as the knowledge graph links them: what each
requirement rests on, which criteria and tests check it, which tasks serve it, who decided what, and what
shipped. It also draws what the project already holds: its areas of code and its documents, the rules and findings
its own files state, its latest assessment, and the groups people named. The records settle into clusters you can
explore, each with how well it is covered, and what is missing is drawn as a dashed placeholder with the fix Rihma
proposes. Filter it, focus on one record, formalize a cluster, and keep the views you use. (FR-GRV1, FR-GRV2; the
graph itself is described in [Knowledge graphs and ontologies](../knowledge-graph.md).)

## Where it is

- **Knowledge graph** in the sidebar: every project you may see, in one view.
- **Knowledge graph** among a project's views: that project only.
- **Ask Rihma**: "Show me how requirements trace to tests in Equipment loans" (or in two projects: "... in
  Equipment loans and Room bookings") answers with what the slice holds, and **Take me there** opens the view
  with those filters. "Explain R-2 in the knowledge graph" explains one record: what it is, its state, what it
  links to and any issue, and Take me there focuses the graph on it. The map's own questions: "Group the graph
  by area" (by links, time, kind, project, named group, who decided), "Which area of Trail game is least
  covered?", "What is missing in the knowledge graph?", "Formalize the docs cluster as 'Design notes'" and "Why
  are the records of the docs cluster together?" are answered from the records, with the fixes, the group or the
  change proposed for you to confirm.
- The command line: `rihmasto graph view <project> [--kinds requirement,criterion,test] [--states open]
  [--focus R-1 --hops 2] [--json]`, or `rihmasto graph view --all` for every project.

## What it shows

Every record the ontology (`kernel/ontology.json`) knows, as a node: the request, questions and assumptions,
requirements (each version), acceptance criteria, held-out checks, tasks, tests on main, cards (changes,
incidents, approvals) and decisions, comments, signals and observations, releases and packs, agent runs, the
models they ran on and the revisions they produced, and the people who answered or decided. Each node has its
kind, a label, a state (open, closed or superseded; a test, a person or a model has none), when its record
began, and the record that holds it. Each link has its relation (has criterion, checked by, serves, derived
from, rests on, decides...) and how it is known; a link a model proposed and no person decided is dashed.

**Issues** are found from the records and shown on the node, in words beside the colour:

| Issue | Means |
|---|---|
| Needs a look (amber ring) | a requirement in force that no test checks; a criterion no test names yet; a test that checks no criterion |
| Contradiction (red ring) | a decision a later change overturned; a requirement resting on an assumption a person refuted; a link to a record that does not exist; an id an amendment restated |

Click an issue above the graph to show only the nodes with an issue.

## Filters

One panel scopes the graph and the table alike (on a phone it is a sheet, behind **Filters**):

- **Kinds**, grouped by family, each with how many match and how many there are;
- **Relations**: only these links;
- **State**: open, closed, superseded;
- **Time**: the last 24 hours, 7, 30 or 90 days, or all records;
- **Find in the graph**: words in the id or the label;
- **Only nodes with an issue**;
- across projects, **Projects**.

The filters live in the address (`#/p/<project>/graph?kinds=requirement,criterion,test&states=open`), so a
view can be bookmarked or sent, and Ask Rihma's Take me there opens exactly that slice.

**Focus**: open a node (click it, or press Enter on it) and choose **Focus here**: the graph keeps that node and
what lies within one to four links of it, in either direction.

A large project stays fast: at most 300 nodes are drawn by default, the focus first, then the nodes with an
issue, then requirements, criteria and tests, newest first, and a note says how many more are not shown, by
kind. Narrow the filters or focus to see them.

## Map, trace and table

**Map** (the default on a wide screen) lets the records settle into clusters. **Group by** chooses how they
group:

- **Area**: the area of the code each record lives in. A project rule or finding is placed by its file, an
  assessment check by its evidence, a requirement or task whose words name a path by that path, and a record
  with no place of its own takes its neighbours' area, else "Not placed in an area". Placement by rule is drawn
  as a dotted link: it is a convention, not a person's decision.
- **Links (community)**: the records that link to each other more than to anything else, found by label
  propagation over the links, the same every time. People and the busiest hubs are left out while it runs (one
  person who signed fifty decisions never swallows the map) and join their neighbours' community afterwards.
- **Time** (buckets of 6 hours, a day, a week or a month, to fit the span), **Kind**, **Project** (across
  projects), **Named group** and **Who decided** (the persona of the decisions within two links).
- **Chosen for you**: by project across projects, by area for a project whose code was read, else by links.

Each cluster is a tinted area with its name, its size and how much of it is tested. Colour and shape still say a
node's family (a triangle is where it lives in the project); the cluster's tint is only its area. Labels follow
the zoom: far out only the clusters' names, closer the busiest records and the one you chose, close up every
label. Click a node: it and its neighbours stay, the rest fades, and its details read all its links (not only those
drawn), what it rests on, what rests on it, its history in the ledger and the file it is kept in. Click a
cluster's name: its panel says why its records are together, how covered it is, what is in it, and offers
**Formalize** (name it as a group; propose it as requirements in one change for the deciders; for a business
owner or product owner, make an epic of its requirements), its **Fix**, and Ask Rihma. With the keyboard, the
arrows move to the nearest node that way, `[` and `]` to the previous and next cluster.

**Layers** in the filters choose what is drawn: Rihmasto's records, the project's own rules and findings, areas
and documents, the latest assessment, named groups, and what is missing. A project with more than 200
superseded versions shows its open and closed records only, and says so.

Below the map, **Now vs what to improve** compares the clusters, biggest gap first: how many records each holds,
how much of what can be tested is, its issues, how much it changed in 30 days, its failed checks and what is
missing, with the fix. The gap counts what has no test, twice each contradiction, each missing piece, and five
when an area changed with nothing captured. Click a name to see the cluster on the map. Across projects, **How deep
each project's knowledge goes** shows each project's layers, marks a project that holds only the starter records
adoption added, and offers its set-up.

**What is missing here** says in words what is missing, each with the fix Rihma proposes: read the code by area,
read the code for alignment (a project on its starter records only), capture what the busy areas need (one change
naming every area that changed with nothing traced), assess the project, read its own sources. **Fix** shows what
it does and writes before anything runs; Confirm applies it, signed by you, and records it in the project's
ledger. The same fixes are in Rihma suggests, and the Knowledge column of the scorecard reads the same rules.

**Trace** is the graph drawn in columns along the trace: what was asked, the requirements, their criteria, the tasks and
tests, then the runs and releases. Colour says a node's family (what was asked and agreed; who decided and what
changed; what was built and checked) and its shape says it again (circle, square, diamond), with its label
beside it. Drag to pan; **+** and **-** (or Ctrl and the mouse wheel, or a trackpad pinch) zoom; **Fit** shows it whole.
With the keyboard, Tab reaches the graph, the arrow keys move between nodes, Enter opens one, Escape closes it.

**Table** shows the same slice as two tables, the nodes and the relations, each node with its state, issues and
a link to its record. On a phone the table is what opens first; the map is one tap away.

## Make it yours

- **Saved views**: **Save this view...** names the current filters ("Only open requirements and their tests").
  Open a saved view from the same menu, make one open first (**Open ... by default**), or delete it.
- **Opens as**: the table on a phone and the map elsewhere (the default), always the map, or always the
  table.
- **Pin to Home** adds the current slice to your Home layout as a *Knowledge graph* widget: what matches, its
  issues, its least covered clusters, and a link back.
- **Reset to default** forgets your views for this project and goes back to the automatic mode.

Views are kept per person in the cockpit's own folder (`_cockpit/graph_views/`), as a Home layout is, and never
in a project's ledger: they are your preference, not a record. Saving one is signed with your name.

## What it never shows

- **Holdout content.** The graph never reads the holdout custody: a held-out check is a node with its verdicts,
  never its scenario.
- **Credentials.** A label that looks like a key or a password is replaced by "[hidden: it looks like a
  credential]".
- **What you may not see.** With access enforced, a project's graph is shown only to someone who holds a
  persona on it, and the view across projects leaves the others out. `--audience` on the command line shows the
  graph as the ontology's other audiences (assistant, verifier, builder) may see it.

Nothing in the view writes a record; the graph is rebuilt from the records on every read. Only Formalize and Fix
write, each after you confirm it, signed. When the records
disagree with the ledger, the view says **Not measured now** and why, and shows nothing rather than something
wrong.

## For developers

- Read model: `kernel/graph_view.py` (filters, layers, the slice, the limits) and `kernel/graph_view_nodes.py`
  (nodes, states, issues, routes). What the project holds: `kernel/graph_context.py`. Clusters and their
  coverage: `kernel/graph_cluster.py`. What is missing and its fixes: `kernel/graph_gaps.py`. A node in depth:
  `kernel/graph_node.py`. Named groups: `kernel/graph_groups.py` (`canon/groups.json`, ledger `group_named`). The
  scorecard's Knowledge area and the fixes provider: `kernel/graph_score.py`. Command: `kernel/graph_view_cli.py`.
  Ask Rihma: `kernel/graph_assist.py` and `kernel/graph_chat.py` (operations `name_group`, `file_change`,
  `read_areas`).
- Routes: `GET /api/projects/<pid>/graph?cluster=&layers=`, `GET /api/graph`, `GET /api/projects/<pid>/graph/node
  ?id=`, `POST /api/projects/<pid>/graph/groups`, `GET` and `PUT /api/graph/prefs` (`cockpit/graph_routes.py`).
- Page: `cockpit/static/graph.js`, `graph_map.js` and `graph_layout.js` (the map: seeded, packed clusters, no
  library), `graph_compare.js` (the coverage strip and the depth table), `graph_formalize.js` (the cluster panel,
  Formalize, Fix, a node's depth), `graph_draw.js` (the trace), `graph_panel.js`, `graph.css`.
- Tests: `tests/test_graph_view.py`, `tests/test_graph_map.py`, `tests/test_ui_graph.py`,
  `tests/test_ui_graph_map.py`.
