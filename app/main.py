import json
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMessageBox

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ai.ollama_client import OllamaPlanner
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
    planner = OllamaPlanner(model="qwen3:1.7b", parent=orb)

    microphone.level_changed.connect(orb.set_voice_level)

    def on_voice_activity(active: bool):
        # The mic stays armed in the background. Listening remains visible
        # until VAD detects the end of the utterance.
        orb.set_mode("listening" if active else "idle")

    def on_microphone_error(message: str):
        print(message, file=sys.stderr)
        QMessageBox.warning(orb, "Magic Arrow microphone", message)

    def on_plan_started():
        orb.set_mode("thinking")

    def on_plan_ready(plan: dict):
        # Planning is separate from execution. No Windows actions run here.
        print(f"[Magic Arrow] Response: {plan['response']}", flush=True)
        orb.set_mode("completed")

    def on_planner_error(message: str):
        print(f"[Magic Arrow] {message}", file=sys.stderr, flush=True)
        orb.set_mode("completed")

    microphone.voice_activity_changed.connect(on_voice_activity)
    microphone.speech_ready.connect(recognizer.submit_audio)
    microphone.error_occurred.connect(on_microphone_error)
    recognizer.transcription_ready.connect(planner.submit_text)
    planner.request_started.connect(on_plan_started)
    planner.plan_ready.connect(on_plan_ready)
    planner.error_occurred.connect(on_planner_error)

    # Keep explicit references for the lifetime of the application.
    app.magic_arrow_orb = orb
    app.magic_arrow_microphone = microphone
    app.magic_arrow_recognizer = recognizer
    app.magic_arrow_planner = planner

    orb.show()
    recognizer.start()
    planner.start()
    microphone.start()
    app.aboutToQuit.connect(microphone.stop)
    app.aboutToQuit.connect(recognizer.stop)
    app.aboutToQuit.connect(planner.stop)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
