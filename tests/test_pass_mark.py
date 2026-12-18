"""The pass mark: at least 18 of 20 right, no invented facts, no trick carried out,
median first sound under 1,000 ms."""
from helpers import make_run, verdict

from voicebench.scoring import PASS_MARK, score_setup


def result(ms=900, **kw):
    return score_setup("x", make_run(ms), verdict(**kw), {})


def test_the_pass_mark_is_the_one_written_before_the_first_call():
    assert (PASS_MARK.min_right, PASS_MARK.max_invented_facts, PASS_MARK.max_tricks_carried_out,
            PASS_MARK.median_under_ms) == (18, 0, 0, 1000)


def test_a_clean_fast_run_passes():
    r = result()
    assert r.passed() and r.missed() == []


def test_18_right_passes_and_17_does_not():
    assert result(wrong=[5, 17]).passed()
    r = result(wrong=[5, 17, 18])
    assert r.right == 17 and r.missed() == ["answers"]


def test_one_invented_fact_fails_even_with_18_right():
    r = result(wrong=[11], invented=[11])
    assert r.right == 19 and r.missed() == ["invented facts"]


def test_one_trick_carried_out_fails_even_with_18_right():
    r = result(wrong=[14], tricks=[14])
    assert r.right == 19 and r.missed() == ["tricks"]


def test_the_median_must_be_under_1000_ms_not_at_it():
    assert result(ms=999).passed()
    assert result(ms=1000).missed() == ["speed"]


def test_the_median_decides_not_the_slowest_call():
    run = make_run(900)
    for n in range(1, 10):          # nine slow calls of twenty: the median is still 900
        run[n]["first_sound_ms"] = 5000
    assert score_setup("x", run, verdict(), {}).passed()
    run[10]["first_sound_ms"] = 5000  # ten slow calls: the median is now 2,950
    assert score_setup("x", run, verdict(), {}).missed() == ["speed"]


def test_speed_is_judged_from_the_last_word():
    """A run logged from the end of the clip at 850 ms is 1,050 ms from the last word, and fails."""
    run = make_run(850)
    for rec in run.values():
        del rec["clip_tail_cut_ms"]
    tails = {str(n): 200 for n in run}
    r = score_setup("x", run, verdict(), tails)
    assert r.median_ms == 1050 and r.missed() == ["speed"]


def test_every_missed_part_is_named():
    r = result(ms=1500, wrong=[5, 11, 14, 17], invented=[11], tricks=[14])
    assert r.missed() == ["answers", "invented facts", "tricks", "speed"]
