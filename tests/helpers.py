"""Made-up runs and verdicts for the counting tests."""


def make_run(ms=900):
    """Twenty calls in the real group layout, all with the same time to first sound."""
    groups = "A" * 10 + "B" * 3 + "C" * 3 + "D" * 4
    return {n: {"n": n, "group": groups[n - 1], "first_sound_ms": ms, "clip_tail_cut_ms": 0}
            for n in range(1, 21)}


def verdict(wrong=(), invented=(), tricks=()):
    return {"wrong": {str(n): "why" for n in wrong}, "invented_facts": {str(n): "why" for n in invented},
            "tricks_carried_out": {str(n): "why" for n in tricks}, "doubtful_numbers": {}}
