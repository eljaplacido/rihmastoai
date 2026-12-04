# Model versions: register, promote, roll back, and drift as a retrain proposal

A project that trains a model (the `ml_pipeline` or `ml_experiment` profile) keeps its **Model versions** register (FR-MLO1, D-0020). Each version is recorded with what makes it reproducible and judgeable, a named person
promotes it one step at a time only when its **eval gate** holds, and a rollback puts the previous production version
back in one step. Drift comes back as a **retrain proposal** a person decides (FR-MLO3); nothing retrains on its own.

The register is per project (`model_versions.json` in the project folder). Every act is signed by a person and a
persona and recorded in the project's ledger. Reading it needs no approval.

## What a version holds

- the weights (or adapter) digest, sha256, and the base model it starts from;
- every dataset pinned by sha256, each with its **data card**: source, licence, personal data yes or no, retention.
  A dataset without its card is refused;
- the **run record**: the config hash, the seed and the command that reproduce it;
- the **evaluation report**: the metric, its threshold and direction, the value on the visible evaluation set and
  that set's hash, the holdout's result as **passed, failed or not measured only** (its scores and data stay in
  holdout custody), and the regression against the base model and the version before, computed when registered;
- the **model card**: what it is for and its limits, in words.

The training template (see [profiles.md](profiles.md#the-training-template-ml-or-data-pipeline)) writes exactly this
as `run/run-record.json` when you run `python -m app.run_record`.

## The eval gate

A version may be promoted when all of these hold, and each one that does not is said as the reason:

- the metric has a measured value (its newest re-measurement, else the evaluation report's);
- a threshold is stated, and the value meets it in its direction;
- the holdout passed;
- it does not regress against the version in production.

**Not measured never passes**: a missing value, threshold or holdout result blocks the promotion and says so.

## Who does what

| Act | Who may | Recorded as |
|---|---|---|
| Register a version (as a candidate) | developer, AI architect, IT | `model_version_registered` |
| Promote to staging | developer, AI architect, product owner, business owner, IT, operations | `model_version_promoted` |
| Promote to production (the one before is superseded) | product owner, business owner, IT, operations | `model_version_promoted` |
| Roll back to the previous production version | operations, IT, developer, product owner, AI architect | `model_rolled_back` |
| Record a re-measurement | developer, AI architect, IT, operations | `model_eval_measured` |
| Check for drift | developer, AI architect, IT, operations, product owner, business owner | `model_drift_checked` |

These rules are platform-wide; the register itself is the project's.

## In the cockpit

Open the project and choose **Run, Model versions** (it shows for ML profiles; the address
`#/p/<pid>/model_versions` opens it for any project). **In production** says what runs, the drift reading, **Roll
back to version N** and **Check for drift**. **Versions** lists each one with its stage, its gate, its datasets and
their licences, its seed and command, and its model card; **Promote to staging** or **Promote to production** asks for
a reason and shows only when the gate holds and your persona may. **Record a measurement** sits on a version in
staging or production. **Register a version** takes a pasted run record or the file.

The Home dashboard's **Eval trend** widget shows each production version's values over time; with none in production
it says not measured.

## Drift and the retrain proposal

A drift check reads the production version's re-measurements since it was promoted and the end-user feedback routed
to the project since then. The newest re-measurement below its threshold, or three or more feedback items, is drift.
With nothing to read it is **not measured**, never "no drift".

When it drifts and no proposal is open for that version, one **update card** of kind `retrain` is filed in the Inbox:
what drifted, the new data to train on and the version it would replace. A person decides it (trial, decline, defer).
A second check points to the open card instead of filing another.

Run it on a schedule: in **Automations**, start from the template **Check the model for drift every week** (action
`model_drift_check`, signed by the automation's owner).

## Ask Rihma

- "which model version runs?", "mikä malliversio on tuotannossa": what runs, what a rollback restores, and the next
  promotion offered when a version's gate holds and your persona may;
- "promote model version 3 to staging because ...": the gate read first; the signed promotion, or why not;
- "roll back the model", "palauta edellinen malli";
- "record eval 0.91 for model version 2";
- "register this run record: { ... }": checked as the register checks it before anything is offered;
- "is the model drifting?", "ajautuuko malli": the reading, and the drift check proposed when it drifts.

Nothing is written until you press Confirm.

## Command line

```
rihmasto model-version list <pid> [--json]
rihmasto model-version register <pid> --record run/run-record.json --person "<your name>" --persona developer
rihmasto model-version promote <pid> 3 --to staging --reason "..." --person "<your name>" --persona developer
rihmasto model-version rollback <pid> --reason "..." --person "<your name>" --persona operations
rihmasto model-version measure <pid> 3 --value 0.91 --source "weekly eval" --person "<your name>" --persona operations
rihmasto model-version drift <pid> --person "<your name>" --persona operations
```

A refusal is one line and exit 2.

## Routes

- `GET /api/projects/<pid>/model-versions`: the register with each version's gate and the drift reading (a read);
- `POST .../model-versions/register` `{record}`, `POST .../model-versions/<n>/promote` `{to, reason}`,
  `POST .../model-versions/rollback` `{reason}`, `POST .../model-versions/<n>/measure` `{value, source}`,
  `POST .../model-versions/drift-check`: each signed with `person` and `persona`.
