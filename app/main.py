import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMessageBox

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.microphone import MicrophoneInput
from app.speech_recognition import SpeechRecognizer
from ui.orb import MagicArrowOrb


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Magic Arrow")
    app.setOrganizationName("Magic Arrow")
    app.setQuitOnLastWindowClosed(True)

    orb = MagicArrowOrb(ROOT / "assets" / "magic-arrow-cursor.svg")
    microphone = MicrophoneInput(parent=orb)
    recognizer = SpeechRecognizer(model_size="small", parent=orb)

    microphone.level_changed.connect(orb.set_voice_level)

    def on_voice_activity(active: bool):
        # The mic stays armed in the background. Listening remains visible
        # until VAD detects the end of the utterance.
        orb.set_mode("listening" if active else "idle")

    def on_microphone_error(message: str):
        print(message, file=sys.stderr)
        QMessageBox.warning(orb, "Magic Arrow microphone", message)

    microphone.voice_activity_changed.connect(on_voice_activity)
    microphone.speech_ready.connect(recognizer.submit_audio)
    microphone.error_occurred.connect(on_microphone_error)

    # Keep explicit references for the lifetime of the application.
    app.magic_arrow_orb = orb
    app.magic_arrow_microphone = microphone
    app.magic_arrow_recognizer = recognizer

    orb.show()
    recognizer.start()
    microphone.start()
    app.aboutToQuit.connect(microphone.stop)
    app.aboutToQuit.connect(recognizer.stop)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
