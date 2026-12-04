# Views per role: Priorities and Product

Two views on each project say what to do, not only what there is. Both are read from the project's records
when they open, by rule (no model), and write nothing. Ask Rihma answers the same questions the same way.

## Priorities (Now)

**Priorities** puts the project's open work in an Eisenhower matrix for the persona you choose:

| Quadrant | When |
|---|---|
| **Do now** | urgent and important |
| **Schedule** | important, not urgent |
| **Delegate** | urgent, not important |
| **Drop** | neither |

The open work is the project's own items (from Scan this project), the Board's tasks, the decisions waiting on
the persona, the assessment's open findings, open incidents and assumptions coming due.

- **Urgent** when it blocks a task or the next step, a gate round failed on it, an incident is open, an
  assumption is due within 3 days, or it is older than 14 days.
- **Important** when it is under an epic or a goal, its severity is high or critical, it is on the next step's
  path, or it is the persona's own kind of work (a developer's tasks, IT's incidents, a product owner's
  decisions and assumptions).

Each item says why it is where it is and opens the thing itself. An item with no date and nothing it blocks is
listed under **Not measured**: its urgency cannot be read, so it is never put in a quadrant as if it could. The
**As** switch reads the matrix for another persona; it changes nothing.

## Product (Now)

**Product** is the product owner's view, and where a product owner lands on a project:

- **Goals**: the project's goal (its canon), then each goal an epic names. An epic that names none serves the
  project's goal.
- Under each goal, its **epics** (the canon's and the project's own) and under each epic its **requirements**,
  each with its acceptance state.
- Each level is **rolled up** from its criteria: verified, held out, claimed, failing. A goal or epic with no
  criterion under it says *Not measured*, never a 0.
- **Waits on the product owner**: epics ready to accept (every criterion verified; its link opens the Board's
  Epics), epics that do not qualify yet, and the cards a product owner decides. Each canon epic on Product has
  **Accept** too (Reopen once accepted), for a product owner or business owner, the same as on the Board.
- **Backlog order**: the requirements not verified yet, by priority, each with its epic and its next task.
- **Suggested links**: for each requirement or own item under no epic, the epic it most likely belongs to, by
  shared code first (a requirement it depends on) and then by shared words, with its confidence and why. A
  business owner or product owner presses **Link**: the requirement is put under that epic through the epic's
  own route, signed with their name. An own item that names no requirement has no Link: put it under its epic
  in its own files.

## Ask Rihma

- "What should I do first?" (or "my priorities", "Eisenhower"): the Do now for your persona, each with why,
  with steps that open each item. Take me there opens Priorities.
- "How are we doing against our goals?": each goal's roll-up and what waits on the product owner as next
  steps. Take me there opens Product.
- "Suggest links" (or "suggest epic links"): the suggested links with their confidence, and for a business owner or product owner a
  proposal for each that you confirm, signed.

"What should I do here?" stays the Start here answer for the page you are on.

These views are per project. Nothing in them is a setting, so nothing is platform-wide here; the convention
*Work belongs to an epic* that the suggestions help with is set in Rihmasto's structure (see
[Development board](development-board.md)).
