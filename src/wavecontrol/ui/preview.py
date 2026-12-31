"""Shows the live picture with the hand points on top."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from wavecontrol.engine import Result
from wavecontrol.tracking import BONES, Hand

# One colour per side. The side is also written next to the hand, so colour is never needed.
COLOURS = {"right": QColor("#3DDBD9"), "left": QColor("#FFB000")}


class Preview(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(320, 200)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAccessibleName("Live camera preview")
        self.message = "Camera off"
        self.result: Result | None = None

    def show_result(self, result: Result) -> None:
        self.result = result
        self.update()

    def show_message(self, message: str) -> None:
        """Remove the picture and show text instead."""
        if self.result is not None or self.message != message:
            self.result = None
            self.message = message
            self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#15171A"))
        if self.result is None:
            painter.setPen(QColor("#F2F4F7"))
            space = self.rect().adjusted(24, 24, -24, -24)
            flags = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap
            painter.drawText(space, int(flags), self.message)
            return
        picture = self.result.picture
        height, width = picture.shape[:2]
        # Uses the picture's own memory. No copy is made or stored.
        image = QImage(picture.data, width, height, width * 3, QImage.Format.Format_RGB888)
        scale = min(self.width() / width, self.height() / height)
        area = QRectF(0, 0, width * scale, height * scale)
        area.moveCenter(QRectF(self.rect()).center())
        painter.drawImage(area, image)
        for hand in self.result.hands:
            self._draw_hand(painter, area, hand)
        if self.result.status.pointer:
            x, y = self.result.status.pointer
            painter.setPen(QPen(QColor("white"), 2))
            painter.setBrush(QColor("#E5002B"))
            place = QPointF(area.x() + x * area.width(), area.y() + y * area.height())
            painter.drawEllipse(place, 9, 9)

    def _draw_hand(self, painter: QPainter, area: QRectF, hand: Hand) -> None:
        dots = [
            QPointF(area.x() + p.x * area.width(), area.y() + p.y * area.height())
            for p in hand.points
        ]
        # A dark line under the coloured one, so it shows on any background.
        for colour, width in ((QColor(0, 0, 0, 160), 6), (COLOURS[hand.side], 3)):
            painter.setPen(QPen(colour, width))
            for start, end in BONES:
                painter.drawLine(dots[start], dots[end])
        painter.setPen(QPen(QColor("black"), 1))
        painter.setBrush(QColor("white"))
        for dot in dots:
            painter.drawEllipse(dot, 4, 4)
        label = f"{hand.side.capitalize()} hand, {hand.side_confidence:.0%}"
        place = QRectF(painter.fontMetrics().boundingRect(label)).adjusted(-6, -4, 6, 4)
        place.moveCenter(dots[0] + QPointF(0, 24))
        painter.fillRect(place, QColor(0, 0, 0, 190))
        painter.setPen(QColor("white"))
        painter.drawText(place, int(Qt.AlignmentFlag.AlignCenter), label)
