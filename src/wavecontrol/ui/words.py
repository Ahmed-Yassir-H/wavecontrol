"""Words that several windows share."""

from wavecontrol.control import Mode
from wavecontrol.engine import State
from wavecontrol.gestures import Gesture

STATUS = {
    State.OFF: "Camera off",
    State.STARTING: "Camera starting...",
    State.ON: "Camera on",
    State.STOPPING: "Camera turning off...",
}
GESTURES = {
    Gesture.SWIPE_RIGHT: "Swipe right",
    Gesture.SWIPE_LEFT: "Swipe left",
    Gesture.OPEN_PALM: "Open palm",
    Gesture.PINCH: "Pinch",
    Gesture.POINT: "Point",
    Gesture.FIST: "Fist",
}
MODES = {Mode.SLIDES: "Slides", Mode.MUSIC: "Music", Mode.OFF: "Off"}


def status_line(state: State, mode: Mode, enabled: bool, slow: bool = False) -> str:
    """One short line that always tells the truth about the camera."""
    if state is not State.ON:
        return STATUS[state]
    text = f"{STATUS[state]}, {MODES[mode] if enabled else 'gestures off'}"
    return f"{text} (add light for swipes)" if slow and enabled else text
