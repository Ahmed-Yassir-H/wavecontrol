from dataclasses import replace

import numpy as np

from ipn_data import Video
from tune import CHOICES, candidates, choose, split_people
from wavecontrol.swipes import SwipeRules

A, B, C = (replace(SwipeRules(), distance=distance) for distance in (0.7, 0.8, 0.9))


def test_calm_settings_win_even_if_others_find_more_swipes() -> None:
    assert choose([(A, 0.9, 5.0), (B, 0.7, 2.0), (C, 0.6, 0.0)]) == B


def test_without_calm_settings_the_calmest_good_one_wins() -> None:
    assert choose([(A, 0.9, 9.0), (B, 0.75, 4.0), (C, 0.3, 2.5)]) == B


def test_settings_of_today_are_always_tried_and_nothing_twice() -> None:
    found = candidates(40)
    assert found[0] == SwipeRules()
    assert len(set(found)) == 40
    assert candidates(40) == found, "the same tries every time"


def test_every_choice_is_a_real_setting() -> None:
    for name, values in CHOICES.items():
        assert getattr(SwipeRules(), name) in values


def test_nobody_is_in_both_groups() -> None:
    def video(name: str) -> Video:
        empty = np.zeros(0)
        return Video(name, (), empty.astype(np.int8), empty.astype(bool), empty.astype(np.float32))

    videos = [video(f"1CM1_{person}_R_#{n}") for person in range(10) for n in range(4)]
    tuning, aside = split_people(videos, 3)
    assert len({v.person for v in aside}) == 3
    assert {v.person for v in tuning}.isdisjoint({v.person for v in aside})
    assert len(tuning) + len(aside) == 40
