"""topout-publish's contract, attacked: a published game is the journal's bytes at its one path, nothing unfinished is
published, nothing is published twice, a source journal is never touched, and a refusal writes nothing."""
from __future__ import annotations

import gzip
import hashlib
import json
import subprocess
import sys
import types
from pathlib import Path

from tests.conftest import ROOT

RUN = json.loads((ROOT / "tests" / "fixtures" / "v1-run.json").read_text())


def _publish(out, *run_dirs):
    return subprocess.run([sys.executable, ROOT / "topout-publish.py", *run_dirs, "--local", out],
                          capture_output=True, text=True, timeout=120, cwd=ROOT)


def _journal(run_dir, index, finished=True, **fields):
    game = run_dir / "game" / str(index)
    game.mkdir(parents=True, exist_ok=True)
    rec = {**RUN, "kind": "run", "model": "m-served", "sampler_name": "s-high", "decision": "verbs", **fields}
    lines = [json.dumps(rec), json.dumps({"kind": "tick", "tick": 0, "game": index})]
    if finished:
        lines.append(json.dumps({"kind": "summary", "termination": "max_pieces", "pieces": 3}))
    (game / "journal.jsonl").write_text("\n".join(lines) + "\n")
    return game / "journal.jsonl"


def _target(out, run_dir, index, model="m-served", sampler="s-high"):
    ident = f"{run_dir.name}/game/{index}/journal.jsonl"
    return out / model / sampler / f"{hashlib.sha256(ident.encode()).hexdigest()}.jsonl.gz"


def _files(out):
    return sorted(p for p in out.rglob("*") if p.is_file() and p.name != "index.json") if out.exists() else []


def test_a_finished_game_is_its_bytes_at_its_one_path_and_the_source_is_untouched(tmp_path):
    run = tmp_path / "play-0-20261124T181428Z"
    src = _journal(run, 0)
    before = (src.read_bytes(), src.stat().st_mtime_ns)
    out = tmp_path / "out"
    r = _publish(out, run)
    assert r.returncode == 0, r.stderr
    target = _target(out, run, 0)
    assert _files(out) == [target]
    assert gzip.decompress(target.read_bytes()) == src.read_bytes()
    assert (src.read_bytes(), src.stat().st_mtime_ns) == before
    assert "1 written, 0 unchanged, 0 still running" in r.stdout


def test_a_real_game_from_topout_play_publishes(fake_engine, tmp_path):
    from tests.conftest import play
    run = tmp_path / "run"
    (run / "game").mkdir(parents=True)
    r, rows = play(fake_engine(), run / "game" / "0", pieces=2)
    assert r.returncode == 0 and rows[-1]["kind"] == "summary"
    rec = rows[0]
    out = tmp_path / "out"
    p = _publish(out, run)
    assert p.returncode == 0, p.stderr
    target = _target(out, run, 0, rec["model"], rec["sampler_name"])
    assert gzip.decompress(target.read_bytes()) == (run / "game" / "0" / "journal.jsonl").read_bytes()


def test_unfinished_and_empty_games_are_counted_never_published_and_a_finished_sibling_is(tmp_path):
    run = tmp_path / "run"
    _journal(run, 0)
    _journal(run, 1, finished=False)
    (run / "game" / "2").mkdir(parents=True)
    (run / "game" / "2" / "journal.jsonl").write_text("")
    (run / "game" / "3").mkdir(parents=True)
    (run / "game" / "3" / "journal.jsonl").write_text(json.dumps({**RUN, "kind": "run", "sampler_name": "s"})
                                                      + "\n{\"kind\": \"tic")     # cut mid-record
    out = tmp_path / "out"
    r = _publish(out, run)
    assert r.returncode == 0, r.stderr
    assert _files(out) == [_target(out, run, 0)]
    assert "1 written, 0 unchanged, 3 still running" in r.stdout


def test_publishing_again_changes_nothing(tmp_path):
    run = tmp_path / "run"
    _journal(run, 0)
    _journal(run, 1)
    out = tmp_path / "out"
    assert _publish(out, run).returncode == 0
    first = {p: p.read_bytes() for p in _files(out)}
    r = _publish(out, run)
    assert r.returncode == 0, r.stderr
    assert "0 written, 2 unchanged" in r.stdout
    assert {p: p.read_bytes() for p in _files(out)} == first


def test_a_file_published_by_another_zlib_build_counts_as_unchanged(tmp_path):
    run = tmp_path / "run"
    src = _journal(run, 0)
    out = tmp_path / "out"
    target = _target(out, run, 0)
    target.parent.mkdir(parents=True)
    target.write_bytes(gzip.compress(src.read_bytes(), compresslevel=1, mtime=12345))   # other bytes, same content
    r = _publish(out, run)
    assert r.returncode == 0, r.stderr
    assert "0 written, 1 unchanged" in r.stdout


def test_the_same_game_through_another_directory_name_is_refused_not_published_twice(tmp_path):
    run = tmp_path / "play-0-20261124T181428Z"
    _journal(run, 0)
    out = tmp_path / "out"
    assert _publish(out, run).returncode == 0
    before = _files(out)
    r = _publish(out, run / "game")                     # the subdirectory: another id, the same game
    assert r.returncode != 0 and "already published" in r.stderr and "Traceback" not in r.stderr
    assert _files(out) == before


def test_a_target_holding_other_content_is_refused(tmp_path):
    run = tmp_path / "run"
    _journal(run, 0)
    out = tmp_path / "out"
    target = _target(out, run, 0)
    target.parent.mkdir(parents=True)
    target.write_bytes(gzip.compress(b"something else\n"))
    r = _publish(out, run)
    assert r.returncode != 0 and "other content" in r.stderr
    assert gzip.decompress(target.read_bytes()) == b"something else\n"


def test_bad_names_and_non_verbs_games_are_refused_and_write_nothing(tmp_path):
    cases = [{"sampler_name": None}, {"sampler_name": ""}, {"sampler_name": ".."}, {"model": "a/b"},
             {"model": None}, {"decision": "chat"}]
    for i, fields in enumerate(cases):
        run = tmp_path / f"run{i}"
        _journal(run, 0, **fields)
        out = tmp_path / f"out{i}"
        r = _publish(out, run)
        assert r.returncode != 0 and "refused" in r.stderr and "Traceback" not in r.stderr, (fields, r.stderr)
        assert _files(out) == [], fields


def test_a_stale_tmp_from_an_interrupted_stage_is_refused_before_anything_is_written(tmp_path):
    run = tmp_path / "run"
    _journal(run, 0)
    out = tmp_path / "out"
    (out / "m-served" / "s-high").mkdir(parents=True)
    stale = out / "m-served" / "s-high" / "x.jsonl.gz.tmp"
    stale.write_bytes(b"partial")
    r = _publish(out, run)
    assert r.returncode != 0 and "stale" in r.stderr
    assert _files(out) == [stale]


def test_sync_only_downloads_it_refuses_a_run_dir_or_push_and_writes_nothing(tmp_path):
    run = tmp_path / "play-0-20261127T000000Z"
    _journal(run, 0)
    out = tmp_path / "out"
    for extra in ([run], ["--push"]):
        p = subprocess.run([sys.executable, ROOT / "topout-publish.py", "--sync", *extra, "--local", out],
                           capture_output=True, text=True, timeout=120, cwd=ROOT)
        assert p.returncode != 0 and "--sync only downloads" in p.stderr
        assert not out.exists()


# --replace: an arm the runs land in holds their games and no others; nothing else moves; a refusal deletes nothing.

def _old_arm(out, tmp_path):
    """The dataset before a rerun: an arm of two old games, and a neighbour whose name starts with the arm's."""
    old, near = tmp_path / "play-0-20261124T000000Z", tmp_path / "play-0-20261125T000000Z"
    _journal(old, 0), _journal(old, 1), _journal(near, 0, sampler_name="s-high-b40k")
    assert _publish(out, old, near).returncode == 0
    return [_target(out, old, 0), _target(out, old, 1)], {p: p.read_bytes() for p in _files(out / "m-served" / "s-high-b40k")}


def test_replace_leaves_the_arm_holding_the_new_games_alone_and_its_neighbour_untouched(tmp_path):
    out = tmp_path / "out"
    old, near = _old_arm(out, tmp_path)
    new = tmp_path / "play-0-20261128T204121Z"
    _journal(new, 0, on_length="rerun"), _journal(new, 1, on_length="rerun")
    r = _publish(out, new, "--replace")
    assert r.returncode == 0, r.stderr
    assert _files(out / "m-served" / "s-high") == sorted([_target(out, new, 0), _target(out, new, 1)])
    assert not any(p.exists() for p in old)
    assert {p: p.read_bytes() for p in _files(out / "m-served" / "s-high-b40k")} == near
    assert "m-served/s-high: replaced, 2 games deleted, 2 games in it" in r.stdout


def test_without_replace_the_old_games_stay(tmp_path):
    out = tmp_path / "out"
    old, _ = _old_arm(out, tmp_path)
    new = tmp_path / "play-0-20261128T204121Z"
    _journal(new, 0, on_length="rerun")
    assert _publish(out, new).returncode == 0
    assert set(old) | {_target(out, new, 0)} == set(_files(out / "m-served" / "s-high"))


def test_replace_with_a_game_still_running_is_refused_and_deletes_and_writes_nothing(tmp_path):
    out = tmp_path / "out"
    _old_arm(out, tmp_path)
    before = {p: p.read_bytes() for p in _files(out)}
    new = tmp_path / "play-0-20261128T204121Z"
    _journal(new, 0, on_length="rerun"), _journal(new, 1, finished=False, on_length="rerun")
    r = _publish(out, new, "--replace")
    assert r.returncode != 0 and "still running" in r.stderr and "Traceback" not in r.stderr
    assert {p: p.read_bytes() for p in _files(out)} == before


def test_replace_whose_staging_is_refused_deletes_nothing(tmp_path):
    out = tmp_path / "out"
    old, _ = _old_arm(out, tmp_path)
    new = tmp_path / "play-0-20261128T204121Z"
    _journal(new, 0, on_length="rerun"), _journal(new, 1, decision="chat", on_length="rerun")
    r = _publish(out, new, "--replace")
    assert r.returncode != 0 and "refused" in r.stderr
    assert all(p.exists() for p in old)


def test_replace_needs_a_run_dir_and_replacing_again_changes_nothing(tmp_path):
    out = tmp_path / "out"
    _old_arm(out, tmp_path)
    r = _publish(out, "--replace")
    assert r.returncode != 0 and "--replace needs" in r.stderr
    new = tmp_path / "play-0-20261128T204121Z"
    _journal(new, 0, on_length="rerun")
    assert _publish(out, new, "--replace").returncode == 0
    after = {p: p.read_bytes() for p in _files(out)}
    r = _publish(out, new, "--replace")
    assert r.returncode == 0 and "0 written, 1 unchanged" in r.stdout and "0 games deleted" in r.stdout
    assert {p: p.read_bytes() for p in _files(out)} == after


# --push and --sync against a Hub held in memory: revisions are dicts of path -> bytes, a commit makes a new one on its
# parent. It stands in for the Hub's file semantics, not its transport; the real one is exercised at the first replace.

class _Hub:
    def __init__(self, files):
        self.revs, self.head, self.commits = {"r0": dict(files)}, "r0", []

    def module(self, tmp):
        hub, mod = self, types.ModuleType("huggingface_hub")

        class Add:
            def __init__(self, path_in_repo, path_or_fileobj):
                self.path_in_repo, self.data = path_in_repo, Path(path_or_fileobj).read_bytes()

        class Delete:
            def __init__(self, path_in_repo, is_folder="auto"):
                self.path_in_repo = path_in_repo

        class Api:
            def repo_exists(self, repo, repo_type):
                return True

            def dataset_info(self, repo):
                return types.SimpleNamespace(sha=hub.head)

            def list_repo_files(self, repo, repo_type, revision):
                return list(hub.revs[revision])

            def create_commit(self, repo, ops, repo_type, commit_message, parent_commit):
                assert parent_commit == hub.head, "parent moved"
                files = dict(hub.revs[hub.head])
                for op in ops:
                    if isinstance(op, Delete):
                        del files[op.path_in_repo]          # the Hub refuses to delete what it does not hold
                    else:
                        files[op.path_in_repo] = op.data
                hub.head = f"r{len(hub.revs)}"
                hub.revs[hub.head] = files
                hub.commits.append((commit_message, ops))
                return types.SimpleNamespace(commit_url=f"hub/{hub.head}", oid=hub.head)

        def snapshot_download(repo, repo_type, revision, local_dir, ignore_patterns):
            for p, data in hub.revs[revision].items():
                t = Path(local_dir) / p
                if p not in ignore_patterns and not t.exists():
                    t.parent.mkdir(parents=True, exist_ok=True)
                    t.write_bytes(data)

        def hf_hub_download(repo, filename, repo_type, revision):
            t = tmp / "hub-dl" / revision / filename
            t.parent.mkdir(parents=True, exist_ok=True)
            t.write_bytes(hub.revs[revision][filename])
            return str(t)

        mod.HfApi, mod.CommitOperationAdd, mod.CommitOperationDelete = Api, Add, Delete
        mod.snapshot_download, mod.hf_hub_download = snapshot_download, hf_hub_download
        return mod


def _run(monkeypatch, capsys, hub, tmp_path, *args):
    import importlib.util
    spec = importlib.util.spec_from_file_location("topout_publish_hub", ROOT / "topout-publish.py")
    pub = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pub)
    monkeypatch.setitem(sys.modules, "huggingface_hub", hub.module(tmp_path))
    monkeypatch.setattr(sys, "argv", ["topout-publish.py", *map(str, args)])
    pub.main()
    return capsys.readouterr().out


def _repo_games(hub, arm):
    return sorted(p for p in hub.revs[hub.head] if p.startswith(arm + "/"))


def test_a_pushed_replace_deletes_only_the_old_arm_and_a_second_copy_follows_on_sync(tmp_path, monkeypatch, capsys):
    seed = tmp_path / "seed"
    old, near = _old_arm(seed, tmp_path)
    hub = _Hub({p.relative_to(seed).as_posix(): p.read_bytes() for p in _files(seed)}
               | {"index.json": (seed / "index.json").read_bytes()})
    first, second = tmp_path / "node1", tmp_path / "node2"
    for local in (first, second):
        _run(monkeypatch, capsys, hub, tmp_path, "--sync", "--local", local)
    new = tmp_path / "play-0-20261128T204121Z"
    _journal(new, 0, on_length="rerun"), _journal(new, 1, on_length="rerun")
    out = _run(monkeypatch, capsys, hub, tmp_path, new, "--local", first, "--push", "--replace")
    want = sorted(_target(first, new, i).relative_to(first).as_posix() for i in (0, 1))
    assert len(hub.commits) == 1 and "2 games, 2 deleted" in out
    assert _repo_games(hub, "m-served/s-high") == want
    assert _repo_games(hub, "m-served/s-high-b40k") == sorted(p.relative_to(seed).as_posix() for p in near)
    assert "index.json" in hub.revs[hub.head]
    out = _run(monkeypatch, capsys, hub, tmp_path, "--sync", "--local", second)
    assert "2 games the repo does not hold" in out and "(m-served/s-high)" in out
    assert [p.relative_to(second).as_posix() for p in _files(second / "m-served" / "s-high")] == want
    assert {p.relative_to(second): p.read_bytes() for p in _files(second / "m-served" / "s-high-b40k")} == \
           {p.relative_to(seed): p.read_bytes() for p in _files(seed / "m-served" / "s-high-b40k")}


def test_a_push_without_replace_deletes_nothing_from_the_repo(tmp_path, monkeypatch, capsys):
    seed = tmp_path / "seed"
    old, _ = _old_arm(seed, tmp_path)
    hub = _Hub({p.relative_to(seed).as_posix(): p.read_bytes() for p in _files(seed)})
    local = tmp_path / "node1"
    new = tmp_path / "play-0-20261128T204121Z"
    _journal(new, 0, on_length="rerun")
    _run(monkeypatch, capsys, hub, tmp_path, new, "--local", local, "--push")
    held = _repo_games(hub, "m-served/s-high")
    assert all(p.relative_to(seed).as_posix() in held for p in old) and len(held) == 3
    assert [type(op).__name__ for op in hub.commits[0][1]].count("Delete") == 0
