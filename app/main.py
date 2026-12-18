import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMessageBox

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.microphone import MicrophoneInput
from ui.orb import MagicArrowOrb


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Magic Arrow")
    app.setOrganizationName("Magic Arrow")
    app.setQuitOnLastWindowClosed(True)

    orb = MagicArrowOrb(ROOT / "assets" / "magic-arrow-cursor.svg")
    microphone = MicrophoneInput(parent=orb)

    microphone.level_changed.connect(orb.set_voice_level)

    def on_voice_activity(active: bool):
        # The mic stays armed in the background. The orb only enters its
        # visible Listening state while speech is actually detected.
        orb.set_mode("listening" if active else "idle")

    def on_microphone_error(message: str):
        print(message, file=sys.stderr)
        QMessageBox.warning(orb, "Magic Arrow microphone", message)

    microphone.voice_activity_changed.connect(on_voice_activity)
    microphone.error_occurred.connect(on_microphone_error)

    # Keep explicit references for the lifetime of the application.
    app.magic_arrow_orb = orb
    app.magic_arrow_microphone = microphone

    orb.show()
    microphone.start()
    app.aboutToQuit.connect(microphone.stop)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
