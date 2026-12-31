"""Words that several windows share."""

from collections.abc import Mapping

from wavecontrol.actions import Action
from wavecontrol.control import Mode
from wavecontrol.engine import State
from wavecontrol.gestures import Gesture

STATUS = {
    State.OFF: "Camera off",
    State.STARTING: "Camera starting...",
    State.ON: "Camera on",
    State.STOPPING: "Camera turning off...",
}
GESTURES: dict[str, str] = {
    Gesture.SWIPE_RIGHT: "Swipe right",
    Gesture.SWIPE_LEFT: "Swipe left",
    Gesture.OPEN_PALM: "Open palm",
    Gesture.PINCH: "Pinch",
    Gesture.POINT: "Point",
    Gesture.FIST: "Fist",
}
ACTIONS = {
    Action.NEXT_SLIDE: "Next slide",
    Action.PREVIOUS_SLIDE: "Previous slide",
    Action.PLAY_PAUSE: "Play/pause",
    Action.NEXT_TRACK: "Next track",
    Action.PREVIOUS_TRACK: "Previous track",
    Action.VOLUME: "Volume",
    Action.POINTER: "Laser pointer",
}
MODES = {Mode.SLIDES: "Slides", Mode.MUSIC: "Music", Mode.OFF: "Off"}


def gesture_name(gesture: str, custom: Mapping[str, str]) -> str:
    """Custom has the names of the user's own gestures, by number."""
    return GESTURES.get(gesture) or custom.get(gesture, "Deleted gesture")


def status_line(state: State, mode: Mode, enabled: bool, slow: bool = False) -> str:
    """One short line that always tells the truth about the camera."""
    if state is not State.ON:
        return STATUS[state]
    text = f"{STATUS[state]}, {MODES[mode] if enabled else 'gestures off'}"
    return f"{text} (add light for swipes)" if slow and enabled else text
