# Discipline boards (board variants)

A game studio does not work in one flow. Art, animation, audio, design, engineering, narrative, UI/UX, QA and
production each keep their own board and hand work to each other. A product team works the same way with design,
frontend, backend, data, QA and ops. The Board offers this as a **board variant**: **Standard** (one Board for the
whole project) or **Disciplines** (one board per discipline). Game studio is the first preset, product team the
second, and a project can name its own disciplines.

## Choose the variant: this project or every project

The **Board variant** control sits in the header of a project's Board. It shows the variant in use and where it
comes from: **This project only** (the project's own choice) or **Every project (platform default)**. Its dialog
does three things:

- choose Standard or Disciplines, and a preset;
- add or rename disciplines and their folders, one per line, such as `Level art: Levels/Art, Assets/Levels`. A
  preset's name changes that discipline. A new name adds one;
- choose where the choice applies: this project, or every project's default. **Use the platform default here**
  drops this project's own choice.

A person signs the choice as a product owner, developer or IT. It is recorded as `board_variant_set`, on the
project or on Rihmasto's own record for the platform default. A business owner or stakeholder is refused, and
nothing changes.

## What the discipline boards show

Once the variant is Disciplines, the discipline boards sit above the project's own work. They read the latest scan
and the project's folders where they are, by rule. Nothing is written into the project.

- **A lane per discipline**, with its cards per column (Backlog, In progress, Review, Done) and its owners. A card
  belongs to the discipline its own item names (a `discipline`, `team`, `department`, `role`, `label` or `area`
  field). Failing that, it belongs to the discipline whose folder holds its file, then to its part, then to its
  owner's team word. A card nothing places is "not said". The Board's **Group by** also offers Discipline.
- **Needs between disciplines**. A need is read from three places:
  - an item's `needs`, `depends_on`, `blocked_by` or `waiting_on` field that names another discipline's item;
  - rows in `NEEDS.md`, such as `- [ ] Art needs rig v2 from Engineering by 2026-12-10 (since 2026-11-20)`
    (a ticked box or "(met)" means met), or rows in `needs.json`;
  - a question in the updates feed (`UPDATES.md`, `2026-12-01 Narrative: is the name final? waiting on Design`).

  Each need is open, met or late. Each shows how long it has been open and its source file and line, and opens a
  drawer that names them. Late needs come first, which is how production reads the list.
- **A heartbeat per discipline**: the newest of its folders' commits, its cards' changes and its lines in the
  updates feed, shown as fresh, medium or stale. A discipline with nothing to read says **no heartbeat read**. That
  means not measured, never 0 and never quiet.
- **Handbooks**: each discipline's handbook, found by rule. Rihmasto looks for `handbook/<discipline>.md`,
  `docs/handbook*/<discipline>*.md`, a skill under `.claude/skills/<discipline>*`, a discipline folder's
  `HANDBOOK.md` or `README.md`, and a section of the top-level `HANDBOOK.md`. A missing handbook is a gap, with
  **How to add it** and Ask Rihma how.

## An example: a small game project

```
Art/HANDBOOK.md        -> Art's handbook
Art/characters/...     -> Art's heartbeat
Audio/sfx/...          -> Audio's heartbeat
Scripts/player.cs      -> Engineering's heartbeat
Design/GDD.md          -> Design's heartbeat
tasks.json             -> {"code": "GAME-2", "title": "Hero walk cycle", "discipline": "Art",
                           "needs": ["GAME-1"], "due": "2026-01-10"}
NEEDS.md               -> - [ ] Audio needs the footstep list from Design by 2027-01-10
UPDATES.md             -> - 2026-10-02 Narrative: is the villain's name final? waiting on Design
```

Art's walk cycle needs Engineering's rig. When the due date passes while the rig is not Done, the need is late.
Narrative's question to Design is an open need. A Story/ folder untouched for weeks makes Narrative's heartbeat
stale. Production has nothing to read, so its heartbeat says "no heartbeat read".

## Ask Rihma

- "switch this project to the game studio board", "use discipline boards for every project", "go back to the
  standard board": Rihma proposes the same signed change as the control, and says whether it applies to this
  project only or to every project.
- "what does art need from engineering?", "which needs are late?": answered from the needs list, with the source of
  each need and the next step (nudge the discipline being waited on, or move the date where it is written).
- "which discipline has gone quiet?": the stale disciplines, and those with no heartbeat read (not measured). When
  the Board is stale, Rihma offers Scan again.
- "where is the audio handbook?": where each handbook is, or how to add a missing one.
- On a standard Board, "show the discipline boards" offers the switch first.

## Routes

| Route | What it does |
|---|---|
| `GET`, `PUT /api/board/variant` | every project's default; `{variant, preset, disciplines}`, signed |
| `GET`, `PUT /api/projects/{pid}/board/variant` | the variant that applies and where it comes from; `{variant, preset, disciplines, scope, inherit}`, signed |
| `GET /api/projects/{pid}/board/disciplines` | the lanes, needs, heartbeats and handbooks |

See also [Project status](project-status.md) for the scan the discipline boards read.
