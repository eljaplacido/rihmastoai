# A board kept outside git, kept in step

Many teams keep their board outside the repository: GitHub issues or a GitHub project, Jira, Linear, a Claude
artifact board, or Notion. Rihmasto never invents a parallel status. **The board is the status master**. Rihmasto
reads the board's items with their own status words and shows them on the Board. It then shows where the board
and Rihmasto's own knowledge differ, and pushes the changes a person chooses.

## Its data model and its export

A skill or a document that names the board usually describes how the board is built. The scan reads that
description by rule, never with a model:

- collections and their fields, from Markdown tables (`| epics | id, title, stage, owner |`);
- status vocabularies (`items status: refine | todo | doing | playtest | shipped`);
- epic stage chains (`need -> validation -> defined -> ready -> delivery`);
- the item code pattern (`GAME-12`), and whether the text calls the board the status master.

The **External board** entry on the Project status card opens a drawer with this data model. Its **Import its
export** takes the board's export, pasted or chosen as a file, as JSON (a list, or `{epics, items}`) or CSV with a
header row. The items become Board cards with their own status words. A word the Board knows goes to its column
(`doing` to In progress). Other words go by their place in the board's vocabulary: the last word is Done, a test or
review word is Review. A word nobody knows goes to Backlog, and the import says so. A named person signs the import,
and it is recorded as `external_board_imported`.

## Link the board: per project, with credentials named platform-wide

The **External board** panel on a project's Board has **Link it** (later **Change** and **Unlink**). A link records:

- **kind**: GitHub issues or a GitHub project (through gh's own sign-in on this computer), GitHub over its API (a
  token), Jira, Linear, a board only your coding agent reaches (agent), or an imported export;
- **address**: `owner/repo`, the project's URL, `https://<site>/browse/KEY`, or a Linear team key. An address that
  carries a password or a token is refused;
- **the token's environment variable**: its **name**, such as `JIRA_TOKEN`, never its value. Rihmasto reads the
  value only when it calls the board, and never keeps, logs or shows it. With no name on the link, the platform-wide
  reference for that kind of board applies;
- **direction**: pull (read only), push, or both;
- **status map**: the board's word = backlog, in_progress, review or done.

The link always belongs to one project. The status map and the credential references can also be set for every
project: **Use this map for every project** in the dialog, or `PUT /board/link` with `scope: "platform"`. The panel
says which map applies: this project only, every project (platform-wide), or the Board's own words. When the scan
found a board named in a skill, the dialog is pre-filled with it. Links are signed by a developer, product owner,
business owner or IT, and recorded as `board_linked` and `board_unlinked`.

## Keep it in step

- **Pull now** reads the board through its adapter. Nothing on the board changes. When the board cannot be read,
  the panel says why ("not read: gh could not list ... sign in with gh auth login"), never 0 items. Until the board
  is read, the state is **not measured**, never "in step".
- **Changes to keep it in step**: each external item is matched to Rihmasto's knowledge by the link kept for it,
  then by its item code (also when the code is in its title), then by its title. Rihmasto's knowledge is the
  project's own cards with a person's moves, and Rihmasto's tasks. Each difference is one of these:
  - **push**: the board is behind ours. Ticked by default;
  - **pull**: ours is behind the board. The board's item shows as its card; the project's own files are never
    written;
  - **create**: our open work the board does not hold. Ticked;
  - **only on the board**: can be ignored;
  - **conflict**: both sides changed since the last sync. Never overwritten: **Keep ours** pushes it next, **Keep
    theirs** puts it in step by your decision.
- **Review the changes and push** lists every ticked change in one signed confirmation. The push runs as a job with
  live progress (also on Jobs). A change the board refuses is reported on its own line and never stops the rest.
  The push is recorded as `board_sync_started` and `board_sync_applied` with the counts.
- A link that only pulls holds its pushes, and says so.

## A board only your coding agent reaches

Rihmasto cannot reach some boards itself, such as a Claude artifact board, Notion, or a tracker behind the agent's
own connector. A coding agent can. Link such a board with kind **agent**. A push then puts the changes in the
agent's outbox. Over Rihma's MCP server the agent:

- reads where the board stands with `rihma_board_read`;
- reads what to change, in the board's own words, with `rihma_board_outbox`;
- reports the board's current items, and which queued changes it applied, with `rihma_board_report`. The report is
  signed as the agent for the server's operator.

The reported items become the pull side, so the panel shows the board as the agent read it.

## Ask Rihma

- "is the studio board in step?", "keep the board in step": the drift from the real plan, with the next step. With
  no link, Rihma proposes linking the board the scan found. Never read: Pull now. Conflicts: settle them first.
  Otherwise: push the N ticked changes.
- "link the board at https://...": proposes the link with the kind its address says.
- "pull the board", "push the board changes", "keep ours for D-...", "unlink the board".
- "what's on the external board?", "what is the board's data model?", "which statuses does it use?".
- "import the board export [...]": with the JSON pasted, Rihma proposes the import. Without it, Rihma says where
  to choose the file.

Each proposal is the panel's own signed request. It is offered only to a persona that may confirm it.

## Routes

| Route | What it does |
|---|---|
| `GET /api/projects/{pid}/external-board` | the panel in one read: link, data model, last import, plan |
| `GET`, `PUT /api/projects/{pid}/board/link` | the link and which map applies; `{kind, address, token_env, direction, status_map}`, `{unlink}`, or `{scope: "platform", status_map, credentials}`, signed |
| `GET /api/projects/{pid}/board/sync` | the plan, the drift, the last pull and push, the push's progress |
| `POST /api/projects/{pid}/board/sync/pull` | read the board now, signed |
| `POST /api/projects/{pid}/board/sync` | `{deltas}`: push the chosen changes as a job, signed |
| `POST /api/projects/{pid}/board/sync/resolve` | `{delta, keep: ours\|theirs\|ignore}`, signed |
| `GET /api/projects/{pid}/board/external` | the data model and the last import |
| `POST /api/projects/{pid}/board/external/import` | `{data, format, url}`: the export imported, signed |

See also [Project status](project-status.md) and [Discipline boards](discipline-boards.md).
