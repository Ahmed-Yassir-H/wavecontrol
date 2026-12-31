"""Light and dark mode, and the few colours of our own. Everything else follows Windows."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget

from wavecontrol.settings import Theme

# Backgrounds for white text. All have a contrast of at least 4.5 to 1: see test_ui.py.
RED, GREY, AMBER, GREEN = "#B42318", "#2E3338", "#8A5A00", "#1F6B3A"
WHITE = "#FFFFFF"
BUTTON_HEIGHT = 40
TEXT_SIZE = 14
TITLE_BAR, FRAME = 40, 8

_SCHEMES = {
    Theme.SYSTEM: Qt.ColorScheme.Unknown,
    Theme.LIGHT: Qt.ColorScheme.Light,
    Theme.DARK: Qt.ColorScheme.Dark,
}


def apply_text_size() -> None:
    """The standard text of Qt is small, and thin strokes can disappear."""
    font = QApplication.font()
    font.setPixelSize(TEXT_SIZE)
    QApplication.setFont(font)


def apply_theme(theme: Theme) -> None:
    QGuiApplication.styleHints().setColorScheme(_SCHEMES[theme])


def fit_to_screen(window: QWidget, width: int, height: int) -> None:
    """Give a window its size, or less if the screen is small or its text is set to be large."""
    screen = window.screen() or QGuiApplication.primaryScreen()
    space = screen.availableGeometry()
    window.resize(
        min(width, space.width() - 2 * FRAME), min(height, space.height() - TITLE_BAR - FRAME)
    )
    middle = space.center()
    window.move(
        max(space.left() + FRAME, middle.x() - window.width() // 2),
        max(space.top(), middle.y() - (window.height() + TITLE_BAR) // 2),
    )


def heading(text: str) -> QLabel:
    label = QLabel(text)
    label.setStyleSheet("font-size: 20px; font-weight: 600;")
    label.setWordWrap(True)
    return label


def paragraph(text: str = "") -> QLabel:
    label = QLabel(text)
    label.setStyleSheet("font-size: 14px;")
    label.setWordWrap(True)
    return label


def notice(name: str) -> QLabel:
    """A box for problems and warnings. Hidden until it has something to say."""
    label = QLabel()
    label.setAccessibleName(name)
    label.setWordWrap(True)
    label.hide()
    return label


def show_notice(label: QLabel, text: str | None, colour: str = AMBER) -> None:
    label.setText(text or "")
    label.setStyleSheet(
        f"background: {colour}; color: {WHITE}; font-size: 14px; padding: 8px 12px;"
        "border-radius: 8px;"
    )
    label.setVisible(bool(text))


def button(text: str) -> QPushButton:
    made = QPushButton(text)
    made.setMinimumHeight(BUTTON_HEIGHT)
    made.setAutoDefault(False)  # Enter in a text field must not press a random button.
    return made
