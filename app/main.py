
import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ai.ollama_client import OllamaPlanner
from app.microphone import MicrophoneInput
from app.speech_recognition import SpeechRecognizer
from ui.orb import MagicArrowOrb
from ui.conversation_pill import ConversationPill


IDLE_SLEEP_MS = 60_000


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

    sleeping = False
    sleep_timer = QTimer(orb)
    sleep_timer.setSingleShot(True)

    def begin_idle_countdown():
        if not sleeping and orb._mode == "idle":
            sleep_timer.start(IDLE_SLEEP_MS)

    def enter_sleep():
        nonlocal sleeping
        if orb._mode == "idle":
            sleeping = True
            orb.set_sleeping(True)

    def wake_from_sleep():
        nonlocal sleeping
        if sleeping:
            sleeping = False
            orb.set_sleeping(False)
            conversation_pill.show_status("Ready when you are")
            begin_idle_countdown()

    sleep_timer.timeout.connect(enter_sleep)
    orb.wake_requested.connect(wake_from_sleep)
    microphone.level_changed.connect(orb.set_voice_level)

    def on_voice_activity(active: bool):
        if sleeping:
            return
        if active:
            sleep_timer.stop()
            orb.set_mode("listening")
            conversation_pill.show_status("Listening...")
        else:
            orb.set_mode("idle")
            begin_idle_countdown()

    def on_transcription(text: str):
        # print(f"[Magic Arrow] UI received transcription: {text}", flush=True)
        conversation_pill.show_message("You", text)
        conversation_pill.raise_()

    def on_plan_started():
        sleep_timer.stop()
        orb.set_mode("thinking")

    def on_plan_ready(plan: dict):
        response = str(plan.get("response", "")).strip()
        if response:
            print(f"[Magic Arrow] Response: {response}", flush=True)
            conversation_pill.show_message("Magic Arrow", response)
        orb.set_mode("completed")
        begin_idle_countdown()

    def on_planner_error(message: str):
        print(f"[Magic Arrow] {message}", file=sys.stderr, flush=True)
        conversation_pill.show_message("Magic Arrow", message)
        orb.set_mode("completed")
        begin_idle_countdown()

    def on_microphone_error(message: str):
        print(message, file=sys.stderr)
        QMessageBox.warning(orb, "Magic Arrow microphone", message)

    microphone.voice_activity_changed.connect(on_voice_activity)
    def on_speech_ready(audio):
        if not sleeping:
            recognizer.submit_audio(audio)

    microphone.speech_ready.connect(on_speech_ready)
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
    begin_idle_countdown()
    recognizer.start()
    planner.start()
    microphone.start()

    app.aboutToQuit.connect(microphone.stop)
    app.aboutToQuit.connect(recognizer.stop)
    app.aboutToQuit.connect(planner.stop)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
