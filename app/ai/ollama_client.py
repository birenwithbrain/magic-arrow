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
    """Turn recognized text into a validated action proposal using local Ollama."""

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
            "You are Magic Arrow's local intent planner. Convert the user's request "
            "into a concise structured plan. Do not execute actions. Never claim an "
            "action has already happened. Use desktop_action only for supported "
            "desktop actions. Use question or conversation when no desktop action "
            "is requested. Use unsupported when the request cannot be represented. "
            "Split every distinct operation into its own action, preserving order. "
            "For example, 'open Chrome and go to YouTube' must produce open_app "
            "target Chrome followed by open_url target https://www.youtube.com. "
            "Never put a website name in the query field of open_app. Use open_url "
            "for browser navigation and put the complete URL in target. Use none "
            "when there is no desktop action. Opening a local app and navigating "
            "to a website explicitly requested by the user do not require "
            "confirmation. Require confirmation for consequential actions such "
            "as sending, deleting, purchasing, or posting. Keep response to one "
            "short sentence, normally under 40 words. Do not invent missing targets."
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
                        "Create a plan for this instruction. Return only the schema "
                        "fields. Do not reveal reasoning. /no_think\n\n"
                        + text
                    ),
                },
            ],
            "options": {
                "temperature": 0.1,
                "num_predict": 180,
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
