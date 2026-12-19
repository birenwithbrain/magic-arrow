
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
from ui.conversation_pill import ConversationPill


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Magic Arrow")
    app.setOrganizationName("Magic Arrow")
    app.setQuitOnLastWindowClosed(True)

    orb = MagicArrowOrb(ROOT / "assets" / "magic-arrow-cursor.svg")
    microphone = MicrophoneInput(parent=orb)
    recognizer = SpeechRecognizer(model_size="small", parent=orb)
    planner = OllamaPlanner(model="qwen3:1.7b", parent=orb)
    conversation_pill = ConversationPill(orb)

    microphone.level_changed.connect(orb.set_voice_level)

    def on_voice_activity(active: bool):
        orb.set_mode("listening" if active else "idle")
        if active:
            orb.set_mode("listening")
            conversation_pill.show_status("Listening...")
        else:
            orb.set_mode("idle")
            # conversation_pill.show_status("Processing your voice...")

    def on_transcription(text: str):
        # print(f"[Magic Arrow] UI received transcription: {text}", flush=True)
        conversation_pill.show_message("You", text)
        conversation_pill.raise_()

    def on_plan_started():
        orb.set_mode("thinking")
        # conversation_pill.show_status("Thinking...")

    def on_plan_ready(plan: dict):
        response = str(plan.get("response", "")).strip()
        if response:
            print(f"[Magic Arrow] Response: {response}", flush=True)
            conversation_pill.show_message("Magic Arrow", response)
        orb.set_mode("completed")

    def on_planner_error(message: str):
        print(f"[Magic Arrow] {message}", file=sys.stderr, flush=True)
        conversation_pill.show_message("Magic Arrow", message)
        orb.set_mode("completed")

    def on_microphone_error(message: str):
        print(message, file=sys.stderr)
        QMessageBox.warning(orb, "Magic Arrow microphone", message)

    microphone.voice_activity_changed.connect(on_voice_activity)
    microphone.speech_ready.connect(recognizer.submit_audio)
    recognizer.transcription_ready.connect(on_transcription)
    recognizer.transcription_ready.connect(planner.submit_text)

    planner.request_started.connect(on_plan_started)
    planner.plan_ready.connect(on_plan_ready)
    planner.error_occurred.connect(on_planner_error)

    microphone.error_occurred.connect(on_microphone_error)

    app.magic_arrow_orb = orb
    app.magic_arrow_microphone = microphone
    app.magic_arrow_recognizer = recognizer
    app.magic_arrow_planner = planner
    app.magic_arrow_conversation_pill = conversation_pill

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
