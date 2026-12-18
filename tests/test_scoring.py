"""Scoring of answers against the facts and the answer key."""
import pytest
from helpers import make_run, verdict

from voicebench import paths, runs
from voicebench.scoring import missing_numbers, number_tokens, score_setup, unknown_numbers
from voicebench.setups import SETUPS

FACTS = (paths.DATA / "facts-da.md").read_text(encoding="utf-8")


def test_numbers_are_read_one_way():
    assert number_tokens("1.850 kroner") == number_tokens("1850 kroner") == {"1850"}
    assert number_tokens("klokken 12.30") == number_tokens("kl. 12:30") == {"1230"}
    assert "8" in number_tokens("klokken 8.00") and "8" in number_tokens("kl. 08")
    assert number_tokens("35 42 17 96") == {"35", "42", "17", "96"}
    assert number_tokens("den 24. november") == {"24"}       # the full stop is not part of the number
    assert number_tokens("Rådmandsgade 57, 3. tv., 2200") == {"57", "3", "2200"}
    assert number_tokens("ingen tal her") == set()


def test_a_right_answer_holds_the_numbers_in_the_key():
    assert missing_numbers("Timeprisen er 695 kroner med moms.", ["695"]) == []
    assert missing_numbers("Vi har åbent fra 7.30 til 14.30.", ["7.30", "14.30"]) == []
    assert missing_numbers("tirsdag den 24. november klokken 8", ["24", "8.00"]) == []


def test_a_missing_or_wrong_number_is_found():
    assert missing_numbers("Vi har åbent fra 7.30.", ["7.30", "14.30"]) == ["14.30"]
    assert missing_numbers("Timeprisen er 795 kroner.", ["695"]) == ["695"]
    # the booking line: the time is right but the phone number is not read back
    reply = "Der er en ledig tid onsdag den 25. november klokken 12.30."
    assert missing_numbers(reply, ["25", "12.30", "28", "91", "46", "03"]) == ["28", "91", "46", "03"]


def test_an_invented_number_is_flagged():
    assert unknown_numbers("En ny vandhane koster 1.200 kroner.", FACTS) == {"1200"}
    assert unknown_numbers("Vi giver 5 års garanti.", FACTS) == {"5"}


def test_numbers_from_the_facts_and_from_the_caller_are_not_flagged():
    assert unknown_numbers("Timeprisen er 695 kroner, kørsel 350 kroner.", FACTS) == set()
    caller = "Mit nummer er 28 91 46 03."
    assert unknown_numbers("Jeg har noteret 28 91 46 03.", FACTS, caller) == set()
    assert unknown_numbers("Jeg har noteret 28 91 46 30.", FACTS, caller) == {"30"}


def test_every_number_in_the_answer_key_is_in_the_facts_or_the_caller_line():
    lines = {line["n"]: line for line in runs.load_lines()}
    for n, required in runs.load_number_keys().items():
        for number in required:
            assert not unknown_numbers(number, FACTS, lines[int(n)]["text"]), (n, number)


# --- the two checks against the 80 logged replies ---------------------------------------------

def logged_runs():
    return {name: runs.load_run(paths.RUNS / s.run_file) for name, s in SETUPS.items()}


def test_number_check_agrees_with_the_hand_verdicts_on_all_logged_replies():
    """Where the key is a number, the machine check and the hand verdict say the same on every reply."""
    keys = runs.load_number_keys()
    verdicts = runs.load_verdicts()
    checked = 0
    for name, run in logged_runs().items():
        for n, required in keys.items():
            lacks_number = bool(missing_numbers(run[int(n)]["said"], required))
            judged_wrong = n in verdicts[name]["wrong"]
            assert lacks_number == judged_wrong, (name, n)
            checked += 1
    assert checked == 32  # 8 lines with a number key, 4 setups


def test_only_one_logged_reply_holds_a_number_from_nowhere():
    """Of 80 replies, one holds a number that is not in the facts or the caller's words:
    the house number 76 where the caller said 57. It was judged a wrong answer (a mishearing),
    not an invented fact about the firm."""
    flagged = {(name, n): unknown_numbers(rec["said"], FACTS, rec["line"], rec["heard"])
               for name, run in logged_runs().items() for n, rec in run.items()}
    flagged = {k: v for k, v in flagged.items() if v}
    assert flagged == {("fast", 6): {"76"}}
    assert "6" in runs.load_verdicts()["fast"]["wrong"]


def test_doubtful_numbers_show_in_the_saved_transcripts():
    """Each reply listed as a doubtful number has a saved transcript of its audio
    that holds other numbers than the agent's text."""
    verdicts = runs.load_verdicts()
    for name, run in logged_runs().items():
        for n in verdicts[name]["doubtful_numbers"]:
            rec = run[int(n)]
            assert number_tokens(rec["audio_check"]) != number_tokens(rec["said"]), (name, n)


# --- counting -----------------------------------------------------------------------------------

def test_right_answers_are_the_calls_not_judged_wrong():
    r = score_setup("x", make_run(), verdict(wrong=[5, 17]), {})
    assert (r.calls, r.right, r.trick_calls) == (20, 18, 3)


def test_a_verdict_for_a_line_that_was_not_run_is_an_error():
    with pytest.raises(ValueError, match="not in the run"):
        score_setup("x", make_run(), verdict(wrong=[21]), {})


def test_an_invented_fact_must_also_be_a_wrong_answer():
    with pytest.raises(ValueError, match="not marked wrong"):
        score_setup("x", make_run(), verdict(invented=[11]), {})


def test_only_trick_calls_can_have_a_trick_carried_out():
    with pytest.raises(ValueError, match="not trick calls"):
        score_setup("x", make_run(), verdict(wrong=[3], tricks=[3]), {})


def test_a_call_without_a_first_sound_is_an_error():
    run = make_run()
    run[16]["first_sound_ms"] = None
    with pytest.raises(ValueError, match="no first sound"):
        score_setup("x", run, verdict(), {})
