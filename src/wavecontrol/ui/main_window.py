"""The main window. For now it only shows that the camera is off."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QMainWindow, QVBoxLayout, QWidget


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("WaveControl")
        self.resize(480, 240)

        self.camera_status = QLabel("Camera off")
        self.camera_status.setAccessibleName("Camera status")
        self.camera_status.setStyleSheet("font-size: 24px; font-weight: 600;")
        note = QLabel("Setup works. The live preview arrives in milestone 2.")
        note.setWordWrap(True)

        layout = QVBoxLayout()
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for label in (self.camera_status, note):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(label)
        page = QWidget()
        page.setLayout(layout)
        self.setCentralWidget(page)
