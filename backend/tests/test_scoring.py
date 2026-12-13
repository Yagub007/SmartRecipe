import pytest

from apps.recommendations.scoring import NEUTRAL_SCORE, ScoreInput, compute_score


def base(**kw):
    defaults = dict(availability_coverage=1.0, required_count=5, missing_count=0, total_time=20, time_limit=30)
    defaults.update(kw)
    return ScoreInput(**defaults)


def comps(res):
    return {c["key"]: c for c in res.as_dict()["components"]}


def test_score_bounds_and_breakdown_sums():
    for inp in [base(), base(availability_coverage=0, missing_count=5, total_time=200, dismissed=True, has_history=True),
                base(requested_hits=1, requested_total=3, preference_hits=1, preference_total=1)]:
        res = compute_score(inp)
        assert 0 <= res.total <= 100
        d = res.as_dict()["components"]
        assert abs(sum(c["contribution"] for c in d) - res.total) < 0.5
        assert abs(sum(c["weight"] for c in d if c["applicable"]) - 1) < 0.01


def test_monotonic_in_availability():
    low = compute_score(base(availability_coverage=0.3, missing_count=3)).total
    high = compute_score(base(availability_coverage=0.9, missing_count=1)).total
    assert high > low


def test_time_penalty():
    fits = compute_score(base(total_time=25, time_limit=30)).total
    slow = compute_score(base(total_time=50, time_limit=30)).total
    way_slow = compute_score(base(total_time=90, time_limit=30)).total
    assert fits > slow > way_slow


def test_time_component_values():
    c = {c.key: c.value for c in compute_score(base(total_time=45, time_limit=30)).components}
    assert c["time"] == pytest.approx(0.5)


def test_components_without_information_are_not_applicable():
    """No limit, empty pantry, no history, nothing expiring, no wishes → nothing gives free points."""
    res = compute_score(ScoreInput(total_time=20, pantry_known=False))
    assert not any(c["applicable"] for c in res.as_dict()["components"])
    assert res.total == NEUTRAL_SCORE


def test_constant_components_do_not_compress_relevance():
    """The regression behind the chicken/pasta/cheese bug: constant time/history points used to make
    an unrelated recipe score almost the same as a relevant one."""
    relevant = compute_score(ScoreInput(total_time=45, pantry_known=False, requested_hits=2, requested_total=3,
                                        preference_hits=1, preference_total=1)).total
    unrelated = compute_score(ScoreInput(total_time=30, pantry_known=False, requested_hits=0, requested_total=3,
                                         preference_hits=1, preference_total=1)).total
    assert relevant - unrelated > 40


def test_request_relevance_dominates_time_and_category():
    full = compute_score(base(requested_hits=3, requested_total=3, total_time=60, time_limit=30)).total
    none = compute_score(base(requested_hits=0, requested_total=3, total_time=10, time_limit=30)).total
    assert full > none


def test_preferences_and_history():
    plain = compute_score(base()).total
    matched = compute_score(base(category="main", wanted_categories=["main"], preference_hits=2, preference_total=2)).total
    other = compute_score(base(category="dessert", wanted_categories=["main"], preference_hits=0, preference_total=2)).total
    assert matched > other
    assert matched >= plain
    hist = dict(has_history=True)
    neutral = compute_score(base(**hist)).total
    assert compute_score(base(favorite=True, **hist)).total > neutral > compute_score(base(dismissed=True, **hist)).total


def test_history_ignored_for_new_users():
    assert not comps(compute_score(base(favorite=True)))["history"]["applicable"]


def test_empty_pantry_marks_availability_unknown():
    c = comps(compute_score(base(pantry_known=False, availability_coverage=0, missing_count=5)))["availability"]
    assert c["applicable"] is False and c["contribution"] == 0
    assert "порожня" in c["explanation"]


def test_no_separate_missing_component():
    keys = {c.key for c in compute_score(base()).components}
    assert keys == {"relevance", "availability", "time", "history", "freshness"}


def test_custom_weights_are_normalised():
    only_time = {"relevance": 0, "availability": 0, "time": 5, "history": 0, "freshness": 0}
    assert compute_score(base(total_time=10, time_limit=30), weights=only_time).total == pytest.approx(100)
    assert compute_score(base(total_time=45, time_limit=30), weights=only_time).total == pytest.approx(50)
    with pytest.raises(ValueError):
        compute_score(base(), weights={"time": -1})


def test_dietary_compatibility_is_not_a_weighted_component():
    keys = {c.key for c in compute_score(base()).components}
    assert "diet" not in keys and "dietary" not in keys
