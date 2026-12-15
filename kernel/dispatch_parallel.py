"""Disjoint-write-scope parallel task batching and serialized rebase-and-verify landing."""

from __future__ import annotations

import concurrent.futures
import fnmatch
import os
import posixpath
import re
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Any

from kernel import git_guard, model_usage
from kernel.gate import judge, run_suite, signal_tests, signal_trace
from kernel.lanes import GIT_ID, KERNEL_GIT_ENV, Lane, Lanes, _git, protected_paths
from kernel.model import run_gnomon_task
from kernel.store import Project

_WILDCARDS = frozenset("*?[")
_FIRST_WC = re.compile(r"[*?[]")


def _norm_segments(glob: str) -> list[str]:
    g, n = glob.replace("\\", "/"), 1
    while n:
        g, n = re.subn(r"\{[^{}]*\}", "*", g)
    norm = posixpath.normpath(g).lstrip("/").casefold()
    if norm in ("", "."):
        return ["**"]
    return [p for p in norm.split("/") if p]


def _wildcard_pair_overlap(a: str, b: str) -> bool:
    pa, pb = a[:_FIRST_WC.search(a).start()], b[:_FIRST_WC.search(b).start()]  # type: ignore[union-attr]
    if not (pa.startswith(pb) or pb.startswith(pa)):
        return False
    sa, sb = a.rsplit("*", 1)[-1], b.rsplit("*", 1)[-1]
    if any(c in _WILDCARDS for c in sa) or any(c in _WILDCARDS for c in sb):
        return True
    return sa.endswith(sb) or sb.endswith(sa)


def _seg_overlap(a: str, b: str) -> bool:
    if a == "**" or b == "**":
        return True
    has_a = any(c in _WILDCARDS for c in a)
    has_b = any(c in _WILDCARDS for c in b)
    if not has_a and not has_b:
        return a == b
    if has_a and has_b:
        return _wildcard_pair_overlap(a, b)
    return fnmatch.fnmatchcase(b, a) if has_a else fnmatch.fnmatchcase(a, b)


def globs_overlap(a: str, b: str) -> bool:
    """Return True if two write globs can possibly match a common repository path."""
    pa, pb = _norm_segments(a), _norm_segments(b)
    for i in range(min(len(pa), len(pb))):
        if pa[i] == "**" or pb[i] == "**":
            return True
        if not _seg_overlap(pa[i], pb[i]):
            return False
    return True


def scopes_disjoint(scope_a: list[str], scope_b: list[str]) -> bool:
    """Return True only when both scopes are non-empty and provably pairwise disjoint."""
    if not scope_a or not scope_b:
        return False
    return not any(globs_overlap(ga, gb) for ga in scope_a for gb in scope_b)


def select_disjoint_batch(contract: dict[str, Any], ready: list[str], max_parallel: int) -> list[str]:
    """Select up to ``max_parallel`` ready tasks with pairwise disjoint ``scope.write`` globs."""
    if max_parallel <= 1 or len(ready) <= 1:
        return ready[:1]
    scopes = {t["id"]: list((t.get("scope") or {}).get("write") or []) for t in contract.get("tasks", [])}
    if not scopes.get(ready[0]):
        return [ready[0]]
    batch = [ready[0]]
    for tid in ready[1:]:
        if len(batch) >= max_parallel:
            break
        cand = scopes.get(tid) or []
        if cand and all(scopes_disjoint(cand, scopes[chosen]) for chosen in batch):
            batch.append(tid)
    return batch


def _match_segments(path_parts: list[str], pat_parts: list[str]) -> bool:
    pi, qi = 0, 0
    while qi < len(pat_parts):
        pat = pat_parts[qi]
        if pat == "**":
            if qi == len(pat_parts) - 1:
                return True
            return any(_match_segments(path_parts[k:], pat_parts[qi + 1:]) for k in range(pi, len(path_parts) + 1))
        if pi >= len(path_parts) or not fnmatch.fnmatchcase(path_parts[pi], pat):
            return False
        pi += 1
        qi += 1
    return pi == len(path_parts)


def matches_any_scope(path: str, scope: list[str]) -> bool:
    """Return True if ``path`` matches at least one glob in ``scope``."""
    parts = [p for p in path.replace("\\", "/").lstrip("/").casefold().split("/") if p]
    return any(_match_segments(parts, _norm_segments(g)) for g in scope)


def _out_of_scope_paths(repo: Path, base: str, head: str, scope: list[str]) -> list[str]:
    if not scope:
        return []
    proc = subprocess.run(
        ["git", *git_guard.flags(), "-c", "core.quotePath=false", "diff", "--name-only", "--no-renames", "-z",
         f"{base}...{head}", "--"],
        cwd=repo, capture_output=True, env={**os.environ, **git_guard.env()}, stdin=subprocess.DEVNULL,
    )
    if proc.returncode != 0:
        return []
    changed = [n.decode("utf-8", "replace") for n in proc.stdout.split(b"\0") if n]
    return [p for p in changed if not matches_any_scope(p, scope)]


def _run_round_loop(project: Project, contract: dict[str, Any], lane: Lane, task_id: str, *, base: str,
                    max_rounds: int, run_cell: Any, v_runner: Any, other: Any, cell_runner: Any,
                    reflex_backoff: tuple[int, ...], scope: list[str], repo_lock: threading.Lock) -> dict[str, Any]:
    from kernel import dispatch as kd
    from kernel.safestop import paused, stop_here

    objections: list[str] = []
    rounds: list[dict[str, Any]] = []
    result = None
    for round_no in range(max_rounds + 1):
        if round_no and paused(project):
            stop_here(project, where=f"{task_id} before round {round_no}")
            kd._set_task(project, task_id, status="pending", rounds=rounds)
            return {"state": "paused", "task": task_id, "rounds": rounds}
        prompt = kd.envelope(project, contract, task_id, base=base, round_no=round_no, objections=objections)
        record, attempts = kd._run_cell(project, lane, prompt, run_cell, task_id=task_id, round_no=round_no,
                                        ingest=cell_runner is None and other is None,
                                        reflex_backoff=reflex_backoff)
        head = lane.commit_all(f"{task_id} round {round_no}: cell work")
        cell = kd._cell_summary(record)
        project.log("cell_ran", {"task": task_id, "round": round_no, "head": head, **cell})
        if record.get("bucket") == "apparatus_failure":
            rounds.append({"round": round_no, "cell": cell, "gate": None})
            objections = [f"the harness failed {attempts} times (an apparatus failure): {record.get('stop_reason')}"]
            break
        with model_usage.for_project(project, task=task_id):
            review = model_usage.timed(v_runner, "verifier")
            result = other.judge(lane.path, base, head, review) if other else \
                judge(lane.path, contract, task_id, base, head, verifier_runner=review)
        project.log("gate", kd.gate_record(task_id, round_no, result))
        rounds.append({"round": round_no, "cell": cell, "gate": result.to_dict()})
        if result.warranted:
            with repo_lock:
                lane.git("push", "-q", "-f", "origin", f"cell/{task_id}:refs/heads/cell/{task_id}")
            return {"state": "warranted", "task": task_id, "base": base, "head": result.head,
                    "verdict": result.verdict, "rounds": rounds, "scope": scope}
        objections = result.objections
    judged = result.head if result is not None else lane.head()
    with repo_lock:
        out = kd._escalate_cell(project, lane, contract, task_id, judged, objections, rounds)
    return {"state": "done", "task": task_id, "outcome": out}


def _prepare_one(project: Project, contract: dict[str, Any], task_id: str, *, lanes: Lanes,
                 repo_lock: threading.Lock, max_rounds: int, cell_runner: Any, verifier_runner: Any,
                 deadline: int, lane_wait: float, reflex_backoff: tuple[int, ...]) -> dict[str, Any]:
    from kernel import dispatch as kd
    from kernel.runners import cell as runners

    other = None if cell_runner else runners.builder(project, contract, task_id, deadline)
    run_cell = cell_runner or (other.run if other else lambda path, prompt: run_gnomon_task(
        path, prompt, role="builder", timeout=deadline + 600, deadline=deadline))
    scope = next((list((t.get("scope") or {}).get("write") or []) for t in contract.get("tasks", [])
                  if t["id"] == task_id), [])
    kd._set_task(project, task_id, status="building")
    with lanes.lease(f"{project.pid}:{task_id}", wait=lane_wait) as lane:
        v_runner = verifier_runner or runners.verifier(project, lane.path)
        with repo_lock:
            base = lane.checkout(project.path("repo.git"), branch=f"cell/{task_id}")
        return _run_round_loop(project, contract, lane, task_id, base=base, max_rounds=max_rounds,
                               run_cell=run_cell, v_runner=v_runner, other=other, cell_runner=cell_runner,
                               reflex_backoff=reflex_backoff, scope=scope, repo_lock=repo_lock)


def _try_rebase(work: Path, current_main: str, base: str, head: str) -> str | None:
    env = {**os.environ, **git_guard.env(), KERNEL_GIT_ENV: "1", "GIT_LFS_SKIP_SMUDGE": "1"}
    _git(work, "checkout", "-q", "-f", head)
    proc = subprocess.run(
        ["git", *git_guard.flags(), *GIT_ID, "rebase", "--onto", current_main, base, "HEAD"],
        cwd=work, capture_output=True, text=True, encoding="utf-8", env=env, stdin=subprocess.DEVNULL,
    )
    if proc.returncode != 0:
        subprocess.run(["git", *git_guard.flags(), "rebase", "--abort"], cwd=work, capture_output=True,
                       env=env, stdin=subprocess.DEVNULL)
        return None
    return _git(work, "rev-parse", "HEAD")


def _reject_stale(project: Project, task_id: str, head: str, why: str, rounds: list[Any]) -> dict[str, Any]:
    from kernel import dispatch as kd

    project.log("merge_rejected", {"task": task_id, "revision": head, "why": why, "error": why})
    return kd._set_task(project, task_id, status="pending", rounds=rounds) | {"status": "stale_main", "why": why}


def _land_prepared(project: Project, contract: dict[str, Any], prep: dict[str, Any], *,
                   permitted_by: str) -> dict[str, Any]:
    from kernel import dispatch as kd

    tid, base, head, rounds = prep["task"], prep["base"], prep["head"], prep["rounds"]
    with tempfile.TemporaryDirectory(prefix="gf-land-") as tmp:
        _git(Path(tmp), "clone", "-q", str(project.path("repo.git")), "w")
        work = Path(tmp) / "w"
        _git(work, "fetch", "-q", "origin", "main", f"refs/heads/cell/{tid}")
        current_main = _git(work, "rev-parse", "refs/remotes/origin/main")
        outside = _out_of_scope_paths(work, base, head, prep["scope"])
        if outside:
            return _reject_stale(project, tid, head, f"changed outside declared scope: {', '.join(outside[:5])}",
                                 rounds)
        if current_main == base:
            _git(work, "push", "-q", "origin", f"{head}:refs/heads/main")
            project.log("merged", {"task": tid, "revision": head, "warranted": prep["verdict"],
                                   "permitted_by": permitted_by})
            return kd._set_task(project, tid, status="merged", revision=head, rounds=rounds, permitted_by=permitted_by)
        rebased = _try_rebase(work, current_main, base, head)
        if rebased is None:
            return _reject_stale(project, tid, head, "parallel rebase conflicted on advanced main", rounds)
        if protected_paths(work, current_main, rebased):
            return _reject_stale(project, tid, head, "rebased commit touched a protected path", rounds)
        run = run_suite(work)
        t_sig, tr_sig = signal_tests(work, run=run), signal_trace(work, contract, tid, run=run)
        if t_sig.verdict != "passed" or tr_sig.verdict != "passed":
            return _reject_stale(project, tid, head, f"post-rebase check failed ({t_sig.verdict}/{tr_sig.verdict})",
                                 rounds)
        _git(work, "push", "-q", "origin", "HEAD:refs/heads/main")
        project.log("merged", {"task": tid, "revision": rebased, "rebased_from": head,
                               "rebased_onto": current_main, "warranted": prep["verdict"],
                               "permitted_by": permitted_by})
        return kd._set_task(project, tid, status="merged", revision=rebased, rounds=rounds, permitted_by=permitted_by)


def build_disjoint_batch(project: Project, contract: dict[str, Any], batch: list[str], *,
                         lanes: Lanes, **kwargs: Any) -> dict[str, dict[str, Any]]:
    """Build ``batch`` concurrently in separate lanes and merge warranted heads onto main serially."""
    from kernel import dispatch as kd
    from kernel.runners import cell as runners

    max_rounds = int(kwargs.get("max_rounds", 2))
    cell_runner = kwargs.get("cell_runner")
    verifier_runner = kwargs.get("verifier_runner")
    deadline = int(kwargs.get("deadline", 1500))
    lane_wait = float(kwargs.get("lane_wait", 3600))
    reflex_backoff = tuple(kwargs.get("reflex_backoff", (30, 120)))
    runners.require_local(project, builder=cell_runner is None, verifier=verifier_runner is None)
    why = runners.refusal(project, builder=cell_runner is None, verifier=verifier_runner is None)
    if why:
        return {tid: runners.refuse(project, tid, why, kd._set_task) for tid in batch}
    repo_lock = threading.Lock()
    prepared: dict[str, dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(batch)) as pool:
        futs = {pool.submit(_prepare_one, project, contract, tid, lanes=lanes, repo_lock=repo_lock,
                            max_rounds=max_rounds, cell_runner=cell_runner, verifier_runner=verifier_runner,
                            deadline=deadline, lane_wait=lane_wait, reflex_backoff=reflex_backoff): tid
                for tid in batch}
        for fut, tid in futs.items():
            prepared[tid] = fut.result()
    permitted_by = kd.AUTONOMY[project.meta["maturity"]]
    outcomes: dict[str, dict[str, Any]] = {}
    for tid in batch:
        item = prepared[tid]
        if item["state"] == "warranted":
            outcomes[tid] = _land_prepared(project, contract, item, permitted_by=permitted_by)
        elif item["state"] == "paused":
            outcomes[tid] = {"status": "paused", "rounds": item["rounds"]}
        else:
            outcomes[tid] = item["outcome"]
    return outcomes
