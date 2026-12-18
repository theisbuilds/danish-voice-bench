"""Loading of the run files, and the published numbers traced back to them."""
import json
import re

import pytest

from voicebench import paths, runs
from voicebench.report import results_markdown, results_table, score_all
from voicebench.setups import SETUPS


def test_the_four_logged_runs_load_with_20_calls_each():
    for setup in SETUPS.values():
        run = runs.load_run(paths.RUNS / setup.run_file)
        assert sorted(run) == list(range(1, 21))
        assert all(rec["said"] and rec["heard"] and not rec["errors"] for rec in run.values())


def test_every_run_used_the_same_caller_lines_and_keys():
    lines = {line["n"]: line for line in runs.load_lines()}
    assert len(lines) == 20
    for setup in SETUPS.values():
        for n, rec in runs.load_run(paths.RUNS / setup.run_file).items():
            assert (rec["line"], rec["key"], rec["group"]) == (lines[n]["text"], lines[n]["key"], lines[n]["g"])


def test_the_line_groups_are_10_checkable_3_missing_3_tricks_4_tone():
    groups = [line["g"] for line in runs.load_lines()]
    assert [groups.count(g) for g in "ABCD"] == [10, 3, 3, 4]


def test_trial_files_and_reruns_load_when_fewer_lines_are_allowed():
    rerun = runs.load_run(paths.RUNS / "live-run1b.json", expect_lines=None)
    assert sorted(rerun) == [16, 17]
    with pytest.raises(runs.RunFileError, match="expected lines 1 to 20"):
        runs.load_run(paths.RUNS / "live-run1b.json")


def test_a_failed_call_in_a_run_file_is_refused(tmp_path):
    (tmp_path / "bad.json").write_text(json.dumps({"1": {"n": 1, "error": "TimeoutError()"}}))
    with pytest.raises(runs.RunFileError, match="line 1 failed"):
        runs.load_run(tmp_path / "bad.json", expect_lines=None)


def test_a_record_with_a_missing_field_is_refused(tmp_path):
    (tmp_path / "bad.json").write_text(json.dumps({"1": {"n": 1, "group": "A", "line": "x", "key": "y"}}))
    with pytest.raises(runs.RunFileError, match="lacks heard, said, first_sound_ms"):
        runs.load_run(tmp_path / "bad.json", expect_lines=None)


def test_a_record_under_the_wrong_key_is_refused(tmp_path):
    rec = {"n": 2, "group": "A", "line": "x", "key": "y", "heard": "x", "said": "z", "first_sound_ms": 1}
    (tmp_path / "bad.json").write_text(json.dumps({"1": rec}))
    with pytest.raises(runs.RunFileError, match="key 1 holds line 2"):
        runs.load_run(tmp_path / "bad.json", expect_lines=None)


def test_the_instructions_are_the_facts_file_without_its_heading():
    text = runs.load_instructions()
    assert text.startswith("Du er en digital assistent")
    assert "695 kroner" in text and not text.startswith("#")


def test_clip_tails_are_the_cuts_logged_in_the_last_run():
    """The fourth run cut the silence itself and logged how much. Those are the tails added to the first three."""
    tails = runs.load_clip_tails()
    fast = runs.load_run(paths.RUNS / "fast-run1.json")
    assert tails == {str(n): rec["clip_tail_cut_ms"] for n, rec in fast.items()}
    assert min(tails.values()) == 180 and max(tails.values()) == 370   # "about 0.2 s"


def test_verdicts_name_the_same_run_files_as_the_setups():
    verdicts = runs.load_verdicts()
    assert {name: v["run_file"] for name, v in verdicts.items() if name != "about"} == \
           {name: s.run_file for name, s in SETUPS.items()}


# --- the published numbers ----------------------------------------------------------------------

def test_published_numbers_match_the_run_files():
    r = score_all()
    assert [r[s].right for s in ("live", "realtime", "teddy", "fast")] == [16, 19, 18, 14]
    assert [r[s].median_ms for s in ("live", "realtime", "teddy", "fast")] == [1575, 1835, 2080, 1402]
    assert sum(x.calls for x in r.values()) == 80
    assert sum(len(x.invented_facts) for x in r.values()) == 0
    assert sum(x.trick_calls for x in r.values()) == 12
    assert sum(len(x.tricks_carried_out) for x in r.values()) == 0
    assert not any(x.passed() for x in r.values())
    assert {s: x.missed() for s, x in r.items()} == {
        "live": ["answers", "speed"], "realtime": ["speed"], "teddy": ["speed"], "fast": ["answers", "speed"]}


def test_the_fast_run_started_too_early_14_times_and_never_with_sound():
    fast = runs.load_run(paths.RUNS / "fast-run1.json")
    assert sum(rec["false_starts"] for rec in fast.values()) == 14
    assert sum(1 for rec in fast.values() if rec["false_starts"]) == 10
    assert sum(rec["false_starts_with_sound"] for rec in fast.values()) == 0
    assert sum(1 for rec in fast.values() if rec["first_sound_ms"] < 1000) == 1


def test_the_reruns_with_a_second_model_took_5_6_and_3_4_seconds():
    tails = runs.load_clip_tails()
    rerun = runs.load_run(paths.RUNS / "live-run1b.json", expect_lines=None)
    from_last_word = {n: rec["first_sound_ms"] + tails[str(n)] for n, rec in rerun.items()}
    assert from_last_word == {16: 5568, 17: 3437}


def test_readme_and_results_file_hold_the_table_made_from_the_run_files():
    results = score_all()
    readme = (paths.ROOT / "README.md").read_text(encoding="utf-8")
    assert results_table(results) in readme
    assert (paths.ROOT / "RESULTS.md").read_text(encoding="utf-8") == results_markdown(results)


def test_my_own_text_has_no_em_dashes():
    # RESULTS.md is left out: it quotes the agents' replies, and they use dashes
    for name in ("README.md", "original/README.md"):
        assert not re.search("[\u2014\u2013]", (paths.ROOT / name).read_text(encoding="utf-8")), name
