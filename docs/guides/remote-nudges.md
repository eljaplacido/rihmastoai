# Nudges on other machines: the remote hook

A nudge reaches a coding agent session through its hook, at its next prompt, tool call or stop
([The agent swarm](agent-swarm.md)). That hook runs on this computer. A session on another machine (a GPU machine, a
build server, a colleague's laptop) is reached through Rihmasto's **remote hook** instead: a small file on that
machine that pulls the session's nudges from the cockpit with a **pull token**.

## Set it up

1. Add the machine to the machines list (**Settings > Machines**), if it is not there yet.
2. On the project's **Swarm**, **Agents on other machines** (or **Settings > Machines** for every project), choose the
   machine, the coding agent and which projects, then **New pull token**. A developer or IT issues it (IT alone in a
   team). The token (`np_...`) is shown once, with what to set up; only its hash is kept. The store is
   platform-wide: one list of pull tokens, each scoped to the projects named, and every row says so.
3. On that machine:
   - put the two lines shown (`RIHMA_PULL_TOKEN=...` and `RIHMA_COCKPIT=https://...`) in the agent's environment,
     never in a file the repository keeps (**Copy the environment**);
   - save the hook: `rihmasto agent-delivery remote-hook > ~/.rihmasto/nudge_remote_hook.py` (one standard-library
     Python file, 3.8 or later);
   - add the hooks shown to `.claude/settings.local.json` in the project's folder there (**Copy the hooks**); git
     ignores that file.

The cockpit is reached from another machine only through its one trusted https front
(`python -m cockpit.server --public-origin https://...`, for example `tailscale serve` or a company reverse proxy).
The hook speaks https only (http on the machine's own loopback) and never follows a redirect.

## What happens then

The hook runs on the session's start, each prompt, each tool call and each stop. It asks the cockpit's intake door
(`POST /i/v1/nudges/pull`) for what waits for that session: at most once a minute on tool calls, always on the
others, with a 3 second timeout. A nudge that waits comes back as the hook's own output, so the agent reads it at its
next step, and the nudge is marked **delivered by remote hook on <machine>**, exactly once. The asks to that agent on
that machine ([Asks delivered automatically](machines-and-asks.md)) ride the same pull. The session's last event is
kept as for a session here, so the Swarm's **Seen** step works the same. The agent's reply
(`POST /i/v1/nudges/answer`) is threaded under the nudge in the channel, vouched for by the person who issued the
token. Whatever fails (no token, the cockpit down, a timeout) the hook prints nothing and exits 0: it never stands in
the agent's way, and it never prints the token.

A session on that machine reads **Hears you on its machine** while its token pulled in the last 10 minutes. A token
that never pulled says so, with the fix: install the remote hook. A pull for a project outside the token's scope,
after **Revoke** or past its expiry (30 days unless set, at most 90) is refused with the reason.

## Ask Rihma and the command line

- "Make claude code on gpu-box hear me", "set up the remote hook on gpu-box", "pull token for gpu-box": the token is
  proposed; you confirm, signed.
- "Which machines hear nudges?", "pull tokens": each token, its machine, scope and last pull.
- "Why can't my agent on gpu-box hear me?": its reach and last pull, and the next step.
- "Revoke pull token NP-1a2b3c": proposed, signed.

```
rihmasto agent-delivery pull-token-issue --machine gpu-box --project <project> --tool claude-code \
    --person "Dana Example" --persona developer
rihmasto agent-delivery pull-tokens
rihmasto agent-delivery pull-token-revoke NP-1a2b3c --person ... --persona ...
rihmasto agent-delivery remote-hook     # prints the hook's file
```

## What is kept

The pull tokens' hashes, scopes and last pulls with Rihmasto's own records; the nudges as before. The ledger records
`nudge_pull_token_issued` and `nudge_pull_token_revoked` (id, machine, projects, who) and `nudge_delivered` with the
machine, never a token or a nudge's words.
