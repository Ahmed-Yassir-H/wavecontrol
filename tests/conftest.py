import os

# Tests never open real windows.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
