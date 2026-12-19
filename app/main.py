import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.actions.executor import ActionExecutor
from app.ai.ollama_client import OllamaPlanner
from app.microphone import MicrophoneInput
from app.speech_recognition import SpeechRecognizer
from app.wake_word import WakeWordDetector
from ui.orb import MagicArrowOrb
from ui.conversation_pill import ConversationPill


# Wake-word support is preserved but disabled while core assistant features are built.
ENABLE_WAKE_WORD = False


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Magic Arrow")
    app.setOrganizationName("Magic Arrow")
    app.setQuitOnLastWindowClosed(True)

    orb = MagicArrowOrb(ROOT / "assets" / "magic-arrow-cursor.svg")
    microphone = MicrophoneInput(parent=orb)
    wake_word = WakeWordDetector(ROOT / "models" / "wake-word" / "sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01", parent=orb)
    recognizer = SpeechRecognizer(model_size="small", parent=orb)
    planner = OllamaPlanner(model="qwen3:1.7b", parent=orb)
    executor = ActionExecutor()
    conversation_pill = ConversationPill(orb)

    sleeping = False

    def on_voice_activity(active: bool):
        if sleeping:
            return
        if active:
            orb.set_mode("listening")
            conversation_pill.show_status("Listening...")
        else:
            orb.set_mode("idle")

    def on_transcription(text: str):
        conversation_pill.show_message("You", text)
        conversation_pill.raise_()

    def on_recognition_rejected(reason: str):
        # Whisper can reject a completed recording without producing a
        # transcription. Close the listening pill instead of leaving it stuck.
        print(f"[Magic Arrow] {reason}", flush=True)
        conversation_pill.dismiss()
        if not sleeping:
            orb.set_mode("idle")

    def on_plan_started():
        orb.set_mode("thinking")

    def on_plan_ready(plan: dict):
        response = str(plan.get("response", "")).strip()
        outcomes = executor.execute_plan(plan)
        if outcomes:
            response = "\n".join(part for part in [response, *outcomes] if part)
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

    def on_speech_ready(audio):
        if not sleeping:
            recognizer.submit_audio(audio)

    microphone.voice_activity_changed.connect(on_voice_activity)
    microphone.speech_ready.connect(on_speech_ready)
    microphone.level_changed.connect(orb.set_voice_level)
    microphone.error_occurred.connect(on_microphone_error)

    recognizer.transcription_ready.connect(on_transcription)
    recognizer.transcription_ready.connect(planner.submit_text)
    recognizer.recognition_rejected.connect(on_recognition_rejected)

    planner.request_started.connect(on_plan_started)
    planner.plan_ready.connect(on_plan_ready)
    planner.error_occurred.connect(on_planner_error)

    if ENABLE_WAKE_WORD:
        from PySide6.QtCore import QTimer

        sleep_timer = QTimer(orb)
        sleep_timer.setSingleShot(True)

        def begin_idle_countdown():
            if not sleeping and orb._mode == "idle":
                sleep_timer.start(60_000)

        def enter_sleep():
            nonlocal sleeping
            if orb._mode == "idle":
                sleeping = True
                microphone.set_command_listening(False)
                orb.set_sleeping(True)
                wake_word.set_enabled(True)

        def wake_from_sleep():
            nonlocal sleeping
            sleep_timer.stop()
            wake_word.set_enabled(False)
            microphone.set_command_listening(True)
            if sleeping:
                sleeping = False
                orb.set_sleeping(False)
            begin_idle_countdown()

        def on_wake_word(keyword: str):
            wake_from_sleep()
            microphone.suppress_until_silence()
            print(f"[Magic Arrow] Wake word detected: {keyword}", flush=True)

        sleep_timer.timeout.connect(enter_sleep)
        wake_word.wake_detected.connect(on_wake_word)
        wake_word.ready.connect(
            lambda: print("[Magic Arrow] Wake-word detector ready.", flush=True)
        )
        wake_word.error_occurred.connect(
            lambda message: print(f"[Magic Arrow] {message}", file=sys.stderr, flush=True)
        )
        microphone.audio_frame.connect(
            wake_word.submit_audio, Qt.ConnectionType.DirectConnection
        )
        orb.wake_requested.connect(wake_from_sleep)
        microphone.voice_activity_changed.connect(
            lambda active: sleep_timer.stop() if active else begin_idle_countdown()
        )
        planner.plan_ready.connect(lambda _plan: begin_idle_countdown())
        planner.error_occurred.connect(lambda _message: begin_idle_countdown())

    app.magic_arrow_orb = orb
    app.magic_arrow_microphone = microphone
    app.magic_arrow_wake_word = wake_word
    app.magic_arrow_recognizer = recognizer
    app.magic_arrow_planner = planner
    app.magic_arrow_executor = executor
    app.magic_arrow_conversation_pill = conversation_pill

    orb.show()
    recognizer.start()
    planner.start()
    microphone.start()

    if ENABLE_WAKE_WORD:
        begin_idle_countdown()
        wake_word.start()
        wake_word.set_enabled(True)
    else:
        # Without a wake phrase, listen for commands continuously.
        microphone.set_command_listening(True)
        print("[Magic Arrow] Wake words are disabled. Continuous command listening is active.", flush=True)

    app.aboutToQuit.connect(microphone.stop)
    app.aboutToQuit.connect(wake_word.stop)
    app.aboutToQuit.connect(recognizer.stop)
    app.aboutToQuit.connect(planner.stop)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
