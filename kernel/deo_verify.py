"""Verify a project's signed decision record on a pull request (FR-DEO1): standard library and openssl only.

This file is copied into a repository as ``.rihmasto/verify_deo.py`` (Rihmasto's DEO export offers it with
``.rihmasto/deo.json`` and ``.rihmasto/deo.pub``), and the workflow kernel/deo.py writes runs it on every pull request:

    python3 .rihmasto/verify_deo.py --project <pid> --base <base ref> --head <head sha>

It checks, and says each failure with its reason (exit 1; 0 when every check holds):

- the canonical digest of the record matches the one it carries (nothing was changed after export);
- the Ed25519 signature is valid against the committed public key (an unsigned record, or a host with no openssl,
  is never passed: the signature is not measured);
- the record is this project's;
- the commit the record names is the pull request's head or an ancestor of it (``git merge-base --is-ancestor``);
- every decision in it had its quorum satisfied;
- the change (``git diff --name-only base...head``) touches no path the record's path guard forbids.
"""

import argparse
import base64
import fnmatch
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile


def canonical(payload):
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _git(args, cwd):
    try:
        done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, str(exc)
    return done.returncode, done.stdout


def check_signature(doc, pub, openssl=None):
    """None when the signature holds, else why not."""
    sig = doc.get("signature") or {}
    if not sig.get("signature_b64"):
        return "the record is unsigned: export it again with a signing key set (Settings, DEO signing)"
    exe = openssl or shutil.which("openssl")
    if not exe:
        return "the signature is not measured: openssl is not installed here"
    if not pub or not os.path.isfile(pub):
        return "the public key is missing: commit .rihmasto/deo.pub beside the record"
    try:
        raw_sig = base64.b64decode(sig["signature_b64"], validate=True)
    except (ValueError, TypeError):
        return "the signature is not valid base64"
    with tempfile.TemporaryDirectory() as td:
        data, sig_f = os.path.join(td, "deo.json"), os.path.join(td, "deo.sig")
        with open(data, "wb") as fh:
            fh.write(canonical(doc.get("deo")))
        with open(sig_f, "wb") as fh:
            fh.write(raw_sig)
        done = subprocess.run([exe, "pkeyutl", "-verify", "-pubin", "-inkey", pub, "-rawin", "-in", data,
                               "-sigfile", sig_f], capture_output=True, text=True, timeout=30, check=False)
    return None if done.returncode == 0 else "the Ed25519 signature does not verify against the committed public key"


def _matches(rel, pat):
    return fnmatch.fnmatch(rel, pat) or (pat.endswith("/**") and rel.startswith(pat[:-2]))


def check_record(doc, project):
    """The checks that need no git: digest, project and quorum."""
    out = []
    deo = doc.get("deo") or {}
    actual = "sha256:" + hashlib.sha256(canonical(deo)).hexdigest()
    if actual != doc.get("digest"):
        out.append("the digest does not match the record: it was changed after export")
    if project and deo.get("project") != project:
        out.append(f"the record is project {deo.get('project')!r}'s, not {project!r}'s")
    held = [d.get("card") for d in deo.get("decisions") or [] if not d.get("quorum_satisfied")]
    if held:
        out.append("these decisions did not meet their quorum: " + ", ".join(str(c) for c in held))
    return out


def _commit(deo, head, cwd):
    """Why the record's commit is not the pull request's head or an ancestor of it, or None."""
    commit = str(deo.get("commit") or "")
    if not commit or commit == "HEAD":
        return "the record names no commit: export it at the commit it decides"
    if head and _git(["merge-base", "--is-ancestor", commit, head], cwd)[0] != 0:
        return f"the record's commit {commit[:12]} is not the head or an ancestor of it"
    return None


def _paths(deo, base, head, cwd):
    """Why the change base...head breaks the record's path guard, or None."""
    if not (base and head):
        return None
    code, text = _git(["diff", "--name-only", f"{base}...{head}"], cwd)
    if code != 0:
        return "the change's paths could not be read (git diff failed): not measured"
    forbidden = (deo.get("path_guard_policy") or {}).get("forbidden_paths") or []
    hits = [f for f in text.splitlines() if any(_matches(f.strip(), p) for p in forbidden)]
    return "the change touches forbidden paths: " + ", ".join(hits[:10]) if hits else None


def check_git(doc, base, head, cwd="."):
    """The checks against the repository: the record's commit is the head or an ancestor, no forbidden path."""
    deo = doc.get("deo") or {}
    return [why for why in (_commit(deo, head, cwd), _paths(deo, base, head, cwd)) if why]


def verify(path, pub, project=None, base=None, head=None, cwd=".", openssl=None):
    """Every reason the record fails; an empty list when it holds."""
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError) as exc:
        return [f"the record cannot be read: {exc}"]
    reasons = check_record(doc, project)
    sig = check_signature(doc, pub, openssl)
    return reasons + ([sig] if sig else []) + check_git(doc, base, head, cwd)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="verify_deo")
    ap.add_argument("--deo", default=".rihmasto/deo.json")
    ap.add_argument("--pub", default=".rihmasto/deo.pub")
    ap.add_argument("--project")
    ap.add_argument("--base")
    ap.add_argument("--head")
    a = ap.parse_args(argv)
    reasons = verify(a.deo, a.pub, a.project, a.base, a.head)
    for r in reasons:
        print("DEO check failed: " + r)
    if not reasons:
        print("DEO verified: digest, signature, project, commit, quorum and path guard hold")
    return 1 if reasons else 0


if __name__ == "__main__":
    sys.exit(main())
