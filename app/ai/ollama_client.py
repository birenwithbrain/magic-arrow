from __future__ import annotations

import json
import queue
import threading
import urllib.error
import urllib.request

from PySide6.QtCore import QObject, Signal


PLAN_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "intent": {
            "type": "string",
            "enum": ["desktop_action", "question", "conversation", "unsupported"],
        },
        "response": {"type": "string"},
        "actions": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {
                        "type": "string",
                        "enum": ["open_app", "open_url", "play_media", "search_web", "none"],
                    },
                    "target": {"type": "string"},
                    "query": {"type": "string"},
                    "requires_confirmation": {"type": "boolean"},
                },
                "required": ["type", "target", "query", "requires_confirmation"],
            },
        },
    },
    "required": ["intent", "response", "actions"],
}


class OllamaPlanner(QObject):
    """Turn recognized text into a concise answer or validated action proposal."""

    request_started = Signal()
    plan_ready = Signal(object)
    error_occurred = Signal(str)

    def __init__(
        self,
        model: str = "qwen3:1.7b",
        host: str = "http://127.0.0.1:11434",
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self.model = model
        self.host = host.rstrip("/")
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._thread = threading.Thread(
            target=self._worker,
            name="MagicArrow-Ollama",
            daemon=True,
        )
        self._started = False
        self._stopping = False

    def start(self) -> None:
        if not self._started:
            self._thread.start()
            self._started = True

    def submit_text(self, text: str) -> None:
        """Queue one Whisper transcription without blocking the GUI thread."""
        cleaned = str(text).strip()
        if cleaned and not self._stopping:
            self._queue.put(cleaned)

    def stop(self) -> None:
        self._stopping = True
        if self._started:
            self._queue.put(None)
            self._thread.join(timeout=3.0)

    def _request_plan(self, text: str) -> dict:
        system_prompt = (
            "You are Magic Arrow, a helpful local desktop voice assistant. "
            "First identify the user's intent, then fill the response and actions fields. "
            "For a QUESTION, answer the question directly in response using your "
            "existing knowledge. Never merely repeat or rephrase the user's question. "
            "Give a useful, clear answer with the key facts and a brief explanation "
            "when helpful. Do not invent facts. If the question depends on live or "
            "changing information you cannot verify, say that briefly. "
            "For CONVERSATION, reply naturally and contextually, such as greeting "
            "the user or responding to thanks. "
            "For DESKTOP_ACTION, do not claim that an action has already happened. "
            "Give a short acknowledgement of what you are going to do, and describe "
            "the action in the actions array. "
            "Use unsupported only when the request cannot be represented by the "
            "supported action types. "
            "Split every distinct desktop operation into its own action, preserving "
            "order. For example, 'open Edge and go to YouTube' must produce "
            "open_app target Edge followed by open_url target https://www.youtube.com. "
            "Use open_app only for applications the user explicitly names. "
            "Never put a website name in the query field of open_app. Use open_url "
            "for browser navigation and put the complete URL in target. Use none "
            "when there is no desktop action. Opening an allowlisted local app and "
            "navigating to a website explicitly requested by the user do not require "
            "confirmation. Require confirmation for consequential actions such "
            "as sending, deleting, purchasing, or posting. "
            "Keep every response concise, normally 30 to 40 words maximum. "
            "Do not reveal reasoning. Do not invent missing action targets."
        )
        payload = {
            "model": self.model,
            "stream": False,
            "format": PLAN_SCHEMA,
            "think": False,
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": (
                        "Understand and respond to this user message. Return only "
                        "the required structured fields. /no_think\n\n"
                        + text
                    ),
                },
            ],
            "options": {
                "temperature": 0.2,
                "num_predict": 220,
            },
        }
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            f"{self.host}/api/chat",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Ollama HTTP {exc.code}: {detail[:500]}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(
                "Cannot reach Ollama at "
                f"{self.host}. Make sure the Ollama server is running."
            ) from exc

        message = result.get("message", {})
        content = message.get("content", "")
        if not content:
            raise RuntimeError("Ollama returned an empty response.")
        try:
            plan = json.loads(content)
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"Qwen returned invalid JSON: {content[:300]}"
            ) from exc

        self._validate_plan(plan)
        return plan

    @staticmethod
    def _validate_plan(plan: object) -> None:
        if not isinstance(plan, dict):
            raise RuntimeError("The AI plan must be a JSON object.")
        if plan.get("intent") not in {
            "desktop_action", "question", "conversation", "unsupported"
        }:
            raise RuntimeError("The AI plan contains an unknown intent.")
        if not isinstance(plan.get("response"), str):
            raise RuntimeError("The AI plan is missing its response.")
        actions = plan.get("actions")
        if not isinstance(actions, list):
            raise RuntimeError("The AI plan is missing its actions list.")
        allowed = {"open_app", "open_url", "play_media", "search_web", "none"}
        for action in actions:
            if not isinstance(action, dict) or action.get("type") not in allowed:
                raise RuntimeError("The AI plan contains an invalid action.")
            if not all(
                isinstance(action.get(key), str) for key in ("target", "query")
            ):
                raise RuntimeError("An action has invalid target or query fields.")
            if not isinstance(action.get("requires_confirmation"), bool):
                raise RuntimeError("An action is missing its confirmation flag.")

    def _worker(self) -> None:
        while True:
            text = self._queue.get()
            if text is None:
                return
            self.request_started.emit()
            try:
                plan = self._request_plan(text)
                print(
                    "[Magic Arrow] AI plan:\n"
                    + json.dumps(plan, ensure_ascii=False, indent=2),
                    flush=True,
                )
                self.plan_ready.emit(plan)
            except Exception as exc:
                message = f"Qwen planning failed: {exc}"
                print(f"[Magic Arrow] {message}", flush=True)
                self.error_occurred.emit(message)
