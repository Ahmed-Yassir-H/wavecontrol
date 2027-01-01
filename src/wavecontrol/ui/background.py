"""What stays visible while the main window is hidden: tray icon, status pill and laser."""

from PySide6.QtCore import QObject, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QCursor,
    QGuiApplication,
    QIcon,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QLabel, QMenu, QSystemTrayIcon, QWidget

from wavecontrol.actions import ActionLog
from wavecontrol.control import Mode, Status
from wavecontrol.engine import Engine, Result, SpeedMeter, State
from wavecontrol.gestures import Gesture
from wavecontrol.ui.theme import AMBER, GREY, RED
from wavecontrol.ui.words import MODES, gesture_name, status_line

# These windows are above all others, never take the keyboard, and let clicks through.
FLOATING = (
    Qt.WindowType.FramelessWindowHint
    | Qt.WindowType.WindowStaysOnTopHint
    | Qt.WindowType.Tool
    | Qt.WindowType.WindowTransparentForInput
    | Qt.WindowType.WindowDoesNotAcceptFocus
)
SHOW_ACTION_FOR = 40  # Turns of the timer: 1.2 seconds.
MORE_THAN_A_MOMENT = 0.2  # Share of the hold time. Most hands show some shape for an instant.


def is_being_held(status: Status) -> bool:
    """True for gestures that take a while. A pinch and pointing start almost at once."""
    is_slow = status.gesture not in (None, Gesture.PINCH, Gesture.POINT)
    return is_slow and MORE_THAN_A_MOMENT < status.hold < 1


class StatusPill(QLabel):
    def __init__(self) -> None:
        super().__init__(None, FLOATING)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAccessibleName("WaveControl status")
        self._shown = ("", "")

    def show_text(self, text: str, colour: str) -> None:
        if (text, colour) == self._shown:
            return
        self._shown = (text, colour)
        self.setText(text)
        self.setStyleSheet("color: white; font-size: 13px; font-weight: 600; padding: 5px 14px;")
        self.update()
        self.adjustSize()
        screen = QGuiApplication.primaryScreen()
        if screen:
            space = screen.availableGeometry()
            self.move(space.right() - self.width() - 16, space.top() + 10)

    def paintEvent(self, event: QPaintEvent) -> None:
        # Drawn here, because Qt leaves out the background of a see-through window.
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(255, 255, 255, 110), 1))
        painter.setBrush(QColor(self._shown[1] or GREY))
        space = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.drawRoundedRect(space, space.height() / 2, space.height() / 2)
        painter.end()
        super().paintEvent(event)


class Laser(QWidget):
    """A red dot on the screen. It never moves or clicks the mouse."""

    SIZE = 34

    def __init__(self) -> None:
        super().__init__(None, FLOATING)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedSize(self.SIZE, self.SIZE)

    def point_at(self, position: tuple[float, float] | None) -> None:
        if position is None:
            self.hide()
            return
        # The screen where the mouse is, so it works with a projector too.
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        if screen is None:
            return
        space = screen.geometry()
        x = space.left() + position[0] * (space.width() - 1)
        y = space.top() + position[1] * (space.height() - 1)
        self.move(round(x - self.SIZE / 2), round(y - self.SIZE / 2))
        if not self.isVisible():
            self.show()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(229, 0, 43, 70))
        painter.drawEllipse(QRectF(1, 1, 32, 32))
        painter.setPen(QPen(QColor("white"), 1.5))
        painter.setBrush(QColor("#E5002B"))
        painter.drawEllipse(QRectF(9, 9, 16, 16))


def make_icon(colour: str, size: int = 64) -> QIcon:
    """A white hand-like wave on a coloured circle. The colour shows if the camera is on."""
    picture = QPixmap(size, size)
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size / 64, size / 64)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(colour))
    painter.drawEllipse(2, 2, 60, 60)
    pen = QPen(QColor("white"), 6)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    for x, top in ((18, 28), (27, 18), (37, 18), (46, 28)):
        painter.drawLine(x, top, x, 46)
    painter.end()
    return QIcon(picture)


class Background(QObject):
    open_window = Signal()
    quit_app = Signal()
    mode_chosen = Signal()

    def __init__(self, engine: Engine, action_log: ActionLog) -> None:
        super().__init__()
        self._engine = engine
        self._log = action_log
        self._actions_seen = action_log.count
        self._show_action = 0
        self._custom_names: dict[str, str] = {}
        self._meter = SpeedMeter()
        self._last: Result | None = None
        self._icons = {colour: make_icon(colour) for colour in (RED, GREY, AMBER)}
        self._colour = GREY

        self.pill = StatusPill()
        self.laser = Laser()
        self.tray = QSystemTrayIcon(self._icons[GREY])
        self.tray.activated.connect(self._tray_clicked)
        self.menu = QMenu()
        self._add("Open WaveControl", self.open_window.emit)
        self.menu.addSeparator()
        self.camera = self._add("Turn camera on", self._engine.switch)
        group = QActionGroup(self)
        self.modes: dict[Mode, QAction] = {}
        for mode, name in MODES.items():
            choice = QAction(f"Mode: {name}", group)
            choice.setCheckable(True)
            choice.triggered.connect(lambda _=False, mode=mode: self._choose_mode(mode))
            self.menu.addAction(choice)
            self.modes[mode] = choice
        self.menu.addSeparator()
        self._add("Quit", self.quit_app.emit)
        self.tray.setContextMenu(self.menu)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self.refresh()

    def _add(self, text: str, when_chosen: object) -> QAction:
        action = QAction(text, self.menu)
        action.triggered.connect(lambda _=False: when_chosen())  # type: ignore[operator]
        self.menu.addAction(action)
        return action

    def _choose_mode(self, mode: Mode) -> None:
        self._engine.set_mode(mode)
        self.mode_chosen.emit()

    def _tray_clicked(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason is QSystemTrayIcon.ActivationReason.Trigger:
            self.open_window.emit()

    def start(self) -> None:
        self.tray.show()
        self.pill.show()
        self._timer.start(30)

    def show_custom_names(self, names: dict[str, str]) -> None:
        self._custom_names = names

    def refresh(self) -> None:
        state, mode = self._engine.state, self._engine.controller.mode
        result = self._engine.latest
        enabled = result.status.enabled if result else True
        self.laser.point_at(result.status.pointer if result else None)
        if result is None:
            self._meter = SpeedMeter()
        elif result is not self._last:
            self._meter.add(result)
        self._last = result

        if state is State.OFF:
            colour = GREY
        else:
            colour = RED if enabled else AMBER
        status = text = status_line(state, mode, enabled, self._meter.is_slow)
        if self._log.count != self._actions_seen:
            self._actions_seen = self._log.count
            self._show_action = SHOW_ACTION_FOR
        if self._show_action:
            self._show_action -= 1
            if self._log.lines and state is State.ON:
                text = f"{text}  |  {self._log.lines[-1]}"
        elif result and is_being_held(result.status):
            # Shows at once that the gesture was noticed, also while the window is hidden.
            name = gesture_name(result.status.gesture or "", self._custom_names)
            text = f"{status}  |  {name}: keep holding"
        self.pill.show_text(text, colour)
        if colour != self._colour:
            self._colour = colour
            self.tray.setIcon(self._icons[colour])
        self.tray.setToolTip(f"WaveControl: {status}")
        self.camera.setText("Turn camera on" if state is State.OFF else "Turn camera off")
        self.camera.setEnabled(state is not State.STOPPING and mode is not Mode.OFF)
        self.modes[mode].setChecked(True)

    def close(self) -> None:
        self._timer.stop()
        self.laser.close()
        self.pill.close()
        self.tray.hide()
