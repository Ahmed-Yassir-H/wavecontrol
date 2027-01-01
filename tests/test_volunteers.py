"""The volunteer test and the report, with a fake camera and made-up people."""

import json
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot

import benchmark
import long_test
import volunteer_test
from benchmark import report
from fakes import FakeCamera, FakeTracker
from long_test import Minute, judge
from made_up_hands import make_hand
from volunteer_test import ASKING, DETAILS, FINISHED, PRACTICE, RUNNING, VolunteerTest
from volunteers import (
    ASK,
    EVERYDAY,
    NOTHING,
    NOW_SECONDS,
    Group,
    Session,
    Step,
    TestRun,
    Trial,
    load,
    make_steps,
    next_person,
    save,
    session_from,
)
from wavecontrol.engine import State
from wavecontrol.gestures import Gesture

RIGHT, LEFT, PALM = Gesture.SWIPE_RIGHT, Gesture.SWIPE_LEFT, Gesture.OPEN_PALM


def person(number: int, good: int = 4, missed: int = 1, group: Group = Group.TEST) -> Session:
    trials = [Trial(RIGHT, RIGHT, 1.0)] * good + [Trial(RIGHT, NOTHING, None)] * missed
    return Session(
        *(f"P{number:02}", group, "2027-01", "abc1234", "bright", "plain", "right", "nothing"),
        tuple(trials),
        everyday_seconds=180,
        everyday={"fist": 1},
        pictures_per_second=30,
        delay_ms=20,
        slow_delay_ms=30,
    )


# What is kept


def test_sessions_survive_saving_and_hold_nothing_personal(tmp_path: Path) -> None:
    path = save(person(1), tmp_path)
    assert load(tmp_path) == [person(1)]
    content = json.loads(path.read_text())
    assert set(content) == {
        *("person", "group", "month", "version", "light", "background", "hand", "on_hand"),
        *("trials", "everyday_seconds", "everyday"),
        *("pictures_per_second", "delay_ms", "slow_delay_ms"),
    }
    assert set(content["trials"][0]) == {"asked", "seen", "seconds"}


def test_a_person_can_come_again_but_never_changes_the_group(tmp_path: Path) -> None:
    assert save(person(1), tmp_path).name == "P01-1.json"
    assert save(person(1), tmp_path).name == "P01-2.json"
    with pytest.raises(ValueError, match="already in the group"):
        save(person(1, group=Group.TUNING), tmp_path)
    assert next_person(load(tmp_path)) == "P02"


def test_person_in_two_groups_is_noticed_when_loading(tmp_path: Path) -> None:
    save(person(1), tmp_path)
    other = json.loads((tmp_path / "P01-1.json").read_text()) | {"group": "tuning"}
    (tmp_path / "P01-2.json").write_text(json.dumps(other))
    with pytest.raises(ValueError, match="two groups"):
        load(tmp_path)


def test_unknown_gesture_is_refused(tmp_path: Path) -> None:
    content = json.loads(save(person(1), tmp_path).read_text())
    content["trials"][0]["seen"] = "typing text"
    with pytest.raises(ValueError, match="unknown"):
        session_from(content)


def test_git_never_takes_volunteer_files() -> None:
    root = Path(benchmark.__file__).resolve().parents[1]
    files = ["volunteers/P01-1.json", "volunteers/new/x.json"]
    found = subprocess.run(
        ["git", "check-ignore", *files], cwd=root, capture_output=True, text=True
    )
    assert found.stdout.split() == files


# The steps


def test_every_gesture_is_asked_equally_often_in_a_mixed_order() -> None:
    first, second = make_steps(5, 180, seed=1), make_steps(5, 180, seed=2)
    asked = [step.asked for step in first if step.asked]
    assert {gesture: asked.count(gesture) for gesture in ASK} == dict.fromkeys(ASK, 5)
    assert asked != [step.asked for step in second if step.asked]
    everyday = [step for step in first if step.is_everyday]
    assert len(everyday) == len(EVERYDAY)
    assert sum(step.seconds for step in everyday) == pytest.approx(180)


def test_run_writes_down_right_wrong_and_missed() -> None:
    steps = [Step("a", 5, asked=RIGHT), Step("b", 5, asked=LEFT), Step("c", 5, asked=PALM)]
    run = TestRun(steps)
    run.tick(100)
    run.saw(RIGHT, 101.2)
    run.saw(LEFT, 101.3)  # Only the first one counts.
    assert not run.tick(101.5)
    assert run.tick(101.8), "a seen gesture ends its step early"
    run.saw(PALM, 103)
    run.tick(103.6)
    assert not run.tick(108)
    run.tick(108.7)
    assert run.step is None
    assert run.trials == [
        Trial(RIGHT, RIGHT, 1.2),
        Trial(LEFT, PALM, 1.2),
        Trial(PALM, NOTHING, None),
    ]


def test_gestures_outside_their_step_are_not_counted_as_right() -> None:
    run = TestRun([Step("rest", 2), Step("now", NOW_SECONDS, asked=RIGHT)])
    run.tick(0)
    run.saw(RIGHT, 1)
    run.tick(2)
    run.tick(2 + NOW_SECONDS)
    assert run.trials == [Trial(RIGHT, NOTHING, None)]
    assert run.everyday == {}


def test_the_end_of_the_gesture_before_is_not_an_answer() -> None:
    run = TestRun([Step("rest", 2), Step("now", 6, asked=Gesture.FIST)])
    run.tick(0)
    for picture in range(90):
        run.saw("point", picture / 30)
        run.tick(picture / 30)
    run.saw("fist", 4)
    run.tick(5)
    assert run.trials == [Trial("fist", "fist", 2.0)]


def test_one_long_mistake_counts_once() -> None:
    run = TestRun([Step("talk", 60, is_everyday=True)])
    run.tick(0)
    for picture in range(90):
        run.saw("pinch", 1 + picture / 30)
    run.saw("pinch", 10)
    run.saw("fist", 10)
    run.tick(60)
    assert run.everyday == {"pinch": 2, "fist": 1}
    assert run.everyday_seconds == 60


# The window


@pytest.fixture
def window(qtbot: QtBot, tmp_path: Path) -> VolunteerTest:
    made = VolunteerTest(
        lambda: FakeCamera(seconds_per_picture=0.015),
        lambda: FakeTracker((make_hand("palm"),)),
        folder=tmp_path,
        repeats=0,
        everyday_seconds=0.4,
    )
    qtbot.addWidget(made)
    made.show()
    return made


def test_nothing_happens_without_consent(window: VolunteerTest, qtbot: QtBot) -> None:
    assert window.pages.currentIndex() == DETAILS
    window.next.click()
    assert window.pages.currentIndex() == DETAILS, "the group must be chosen first"
    choose_group(window)
    window.next.click()
    assert window.pages.currentIndex() == ASKING
    assert not window.next.isEnabled()
    window.next.click()
    assert window.pages.currentIndex() == ASKING
    assert window.engine.state is State.OFF


def choose_group(window: VolunteerTest) -> None:
    assert window.group.currentData() == ""
    window.group.setCurrentIndex(window.group.findData(str(Group.TEST)))


def go_to_the_end(window: VolunteerTest, qtbot: QtBot) -> None:
    choose_group(window)
    window.next.click()
    window.agree.setChecked(True)
    window.next.click()
    assert window.pages.currentIndex() == PRACTICE
    qtbot.waitUntil(lambda: "Open palm" in window.noticed.text())
    window.next.click()
    assert window.pages.currentIndex() == RUNNING
    qtbot.waitUntil(lambda: window.pages.currentIndex() == FINISHED, timeout=15000)
    assert window.engine.state is State.OFF


def test_whole_test_is_saved_only_after_the_last_question(
    window: VolunteerTest, qtbot: QtBot, tmp_path: Path
) -> None:
    go_to_the_end(window, qtbot)
    assert list(tmp_path.iterdir()) == []
    window.next.click()
    (session,) = load(tmp_path)
    assert session.person == "P01"
    assert session.group is Group.TEST
    assert session.everyday_seconds >= 0.4
    assert session.pictures_per_second > 5
    assert session.delay_ms >= 0


def test_results_can_be_deleted_at_the_end(
    window: VolunteerTest, qtbot: QtBot, tmp_path: Path
) -> None:
    go_to_the_end(window, qtbot)
    assert "Delete" in window.stop.text()
    window.stop.click()
    assert list(tmp_path.iterdir()) == []


def test_stopping_early_releases_the_camera_and_saves_nothing(
    window: VolunteerTest, qtbot: QtBot, tmp_path: Path
) -> None:
    choose_group(window)
    window.next.click()
    window.agree.setChecked(True)
    window.next.click()
    qtbot.waitUntil(lambda: window.engine.state is State.ON)
    window.stop.click()
    assert window.engine.state is State.OFF
    assert list(tmp_path.iterdir()) == []


def test_group_of_a_known_person_cannot_be_changed(qtbot: QtBot, tmp_path: Path) -> None:
    save(person(1, group=Group.TUNING), tmp_path)
    window = VolunteerTest(FakeCamera, FakeTracker, folder=tmp_path)
    qtbot.addWidget(window)
    assert window.group.isEnabled()
    window.person.setCurrentIndex(window.person.findData("P01"))
    assert window.group.currentData() == Group.TUNING
    assert not window.group.isEnabled()


def test_consent_says_what_matters() -> None:
    for word in ("camera", "never saved", "stop at any time", "delete", "published"):
        assert word in volunteer_test.CONSENT


# The report


def test_only_test_people_count() -> None:
    sessions = [person(1), person(2, good=0, missed=5, group=Group.TUNING)]
    sessions.append(person(3, good=0, missed=5, group=Group.DEVELOPER))
    text = report(sessions)
    assert "1 people, 1 sessions, 5 tries" in text
    assert "| Gestures recognised | 95% | 80%" in text


def test_report_warns_about_too_few_people_and_hides_small_groups() -> None:
    few = report([person(n) for n in range(1, 4)])
    assert "Only 3 of at least 10 people" in few
    assert "too few people" in few
    assert "under 5" in few
    many = report([person(n) for n in range(1, 12)])
    assert "Only" not in many
    assert "| Light: bright | 11 | 80% |" in many


def test_confusion_matrix_and_false_triggers() -> None:
    wrong = replace(person(1), trials=(Trial(LEFT, RIGHT, 1.0), Trial(LEFT, LEFT, 2.0)))
    text = report([wrong])
    assert "| Swipe left | 1 | 1 | 0 | 0 | 0 | 0 | 0 |" in text
    assert "| Fist | 1 | 20.0 |" in text
    assert "| False triggers per hour | under 2 | 20.0 |" in text


def test_report_without_people_invents_nothing() -> None:
    assert "No test people yet" in report([])


def test_range_is_wider_when_people_differ() -> None:
    same = benchmark.likely_range([person(n, 4, 4) for n in range(10)])
    different = benchmark.likely_range([person(n, 8 * (n % 2), 8 * (1 - n % 2)) for n in range(10)])
    assert same == (0.5, 0.5)
    assert different[1] - different[0] > 0.3


# The long test


def minutes(**growth: float) -> list[Minute]:
    start = Minute(200, 30, 400, 0.2, 1800, 0.7, 20, 2)
    return [
        replace(start, **{key: getattr(start, key) + step * n for key, step in growth.items()})
        for n in range(30)
    ]


def test_steady_app_passes_and_problems_are_named() -> None:
    assert judge(minutes()) == []
    assert "Memory grew" in judge(minutes(memory_mb=3))[0]
    assert "delay grew" in judge(minutes(delay_ms=1))[0]
    assert "Threads grew" in judge(minutes(threads=1))[0]
    assert "Pictures per minute fell" in judge(minutes(pictures=-40))[0]


def test_a_slower_laptop_is_not_blamed_on_the_app() -> None:
    assert judge(minutes(delay_ms=1, laptop_ms=0.1)) == []


def test_memory_of_the_warm_up_does_not_count() -> None:
    steady = minutes()
    early = [replace(steady[0], memory_mb=50)] * long_test.WARM_UP
    assert judge(early + steady[long_test.WARM_UP :]) == []
    assert "too short" in judge(steady[:5])[0]
