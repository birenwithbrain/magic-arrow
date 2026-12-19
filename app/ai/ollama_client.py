
from __future__ import annotations

import json
import queue
import re
import threading
import urllib.error
import urllib.request
from urllib.parse import urlparse

from PySide6.QtCore import QObject, Signal

from app.app_registry import resolve_app_name, supported_app_names


WEBSITE_HOMEpages = {
    "youtube": "https://www.youtube.com/",
    "google": "https://www.google.com/",
    "github": "https://github.com/",
    "gmail": "https://mail.google.com/",
    "chatgpt": "https://chatgpt.com/",
    "openai": "https://openai.com/",
    "linkedin": "https://www.linkedin.com/",
    "instagram": "https://www.instagram.com/",
    "facebook": "https://www.facebook.com/",
    "reddit": "https://www.reddit.com/",
    "stackoverflow": "https://stackoverflow.com/",
    "stack overflow": "https://stackoverflow.com/",
    "amazon": "https://www.amazon.com/",
    "flipkart": "https://www.flipkart.com/",
    "claude": "https://claude.ai/",
    "gemini": "https://gemini.google.com/",
    "aws": "https://aws.amazon.com/",
    "aws console": "https://console.aws.amazon.com/",
    "microsoft": "https://www.microsoft.com/",
    "outlook": "https://outlook.live.com/",
    "wikipedia": "https://www.wikipedia.org/",
    "netflix": "https://www.netflix.com/",
    "spotify": "https://open.spotify.com/",
}


PLAN_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "intent": {
            "type": "string",
            "enum": [
                "desktop_action",
                "question",
                "conversation",
                "unsupported",
            ],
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
                        "enum": [
                            "open_app",
                            "open_url",
                            "play_media",
                            "search_web",
                            "none",
                            "mouse_move",
                            "mouse_click",
                            "scroll",
                            "type_text",
                            "press_key",
                            "hotkey",
                            "inspect_windows",
                            "inspect_window",
                            "click_element",
                            "type_into_element",
                        ],
                    },
                    "target": {"type": "string"},
                    "query": {"type": "string"},
                    "requires_confirmation": {"type": "boolean"},
                    "x": {"type": "integer"},
                    "y": {"type": "integer"},
                    "button": {"type": "string", "enum": ["left", "right", "middle"]},
                    "clicks": {"type": "integer"},
                    "amount": {"type": "integer"},
                    "text": {"type": "string"},
                    "key": {"type": "string"},
                    "keys": {"type": "array", "items": {"type": "string"}},
                    "name": {"type": "string"},
                    "window": {"type": "string"},
                },
                "required": [
                    "type",
                    "target",
                    "query",
                    "requires_confirmation",
                ],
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

        # Short-term conversation memory: 6 exchanges.
        self._conversation_history: list[dict[str, str]] = []
        self._max_history_messages = 12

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

    def _remember_plan(self, text: str, plan: dict) -> None:
        """Store one successful user/assistant exchange in the rolling window."""
        self._conversation_history.extend([
            {"role": "user", "content": text},
            {
                "role": "assistant",
                "content": json.dumps(plan, ensure_ascii=False),
            },
        ])
        self._conversation_history = (
            self._conversation_history[-self._max_history_messages:]
        )

    @staticmethod
    def _simple_open_target(text: str) -> tuple[str, str] | None:
        """Resolve exact website names and explicit open-site commands."""
        cleaned = text.strip().casefold().strip(" .!?")
        if not cleaned:
            return None

        # A bare, exact known website name is also a valid open request.
        if cleaned in WEBSITE_HOMEpages:
            return cleaned, WEBSITE_HOMEpages[cleaned]

        match = re.match(
            r"^(?:please\s+)?(?:open|launch|visit|go to)\s+(.+)$",
            cleaned,
        )
        if not match:
            return None

        name = re.sub(r"\s+(?:website|web site|site)$", "", match.group(1))
        name = name.strip(" .!?")
        if not name:
            return None

        url = WEBSITE_HOMEpages.get(name)
        if url:
            return name, url

        # Never guess a destination or turn an unknown "open X" into a search.
        return ("__unknown__", name)

    @staticmethod
    def _simple_open_app_target(text: str) -> str | None:
        """Resolve common app-name transcription variants in explicit open commands."""
        cleaned = text.strip().casefold().strip(" .!?")
        match = re.match(
            r"^(?:please\s+)?(?:open|launch|start)\s+(.+)$",
            cleaned,
        )
        if not match:
            return None

        spoken_name = re.sub(r"\s+(?:app|application)$", "", match.group(1))
        spoken_name = spoken_name.strip(" .!?")

        return resolve_app_name(spoken_name)

    @staticmethod
    def _simple_desktop_command(text: str) -> dict | None:
        """Resolve unambiguous short desktop commands before website inference."""
        cleaned = text.strip().casefold().strip(" .!?")
        # Whisper may prepend a short false-positive fragment. Only accept a
        # clear final imperative clause, never infer a target from that fragment.
        clauses = re.split(r"[.!?]+", cleaned)
        command = clauses[-1].strip() if clauses else cleaned

        down = re.fullmatch(
            r"(?:scroll|roll)\s+down(?:\s+(\d+)\s+notches?)?(?:\s*,\s*(?:scroll|roll)\s+down)*",
            command,
        )
        if down:
            repeats = command.count("scroll down") + command.count("roll down")
            notches = int(down.group(1) or 3)
            amount = -min(10, max(1, notches * max(1, repeats)))
            return {
                "intent": "desktop_action",
                "response": "Scrolling down.",
                "actions": [{
                    "type": "scroll", "target": "", "query": "",
                    "requires_confirmation": False, "amount": amount,
                }],
            }
        up = re.fullmatch(
            r"(?:scroll|roll)\s+up(?:\s+(\d+)\s+notches?)?(?:\s*,\s*(?:scroll|roll)\s+up)*",
            command,
        )
        if up:
            repeats = command.count("scroll up") + command.count("roll up")
            notches = int(up.group(1) or 3)
            amount = min(10, max(1, notches * max(1, repeats)))
            return {
                "intent": "desktop_action",
                "response": "Scrolling up.",
                "actions": [{
                    "type": "scroll", "target": "", "query": "",
                    "requires_confirmation": False, "amount": amount,
                }],
            }
        click_element = re.fullmatch(
            r"(?:please\s+)?click\s+(?:in\s+)?(?:the\s+)?(.+?)\s+(?:box|field)",
            command,
        )
        if click_element:
            element_name = f"{click_element.group(1).strip()} box"
            return {
                "intent": "desktop_action",
                "response": f"Looking for the {element_name}.",
                "actions": [{
                    "type": "click_element", "target": "", "query": "",
                    "requires_confirmation": False, "name": element_name,
                    "window": "",
                }],
            }
        if re.fullmatch(r"(?:please\s+)?click", command):
            return {
                "intent": "conversation",
                "response": "What would you like me to click? You can name a button or UI element.",
                "actions": [],
            }
        if re.fullmatch(r"(?:please\s+)?type(?:\s+text)?", command):
            return {
                "intent": "conversation",
                "response": "What text should I type, and where should I enter it?",
                "actions": [],
            }
        return None

    def _request_plan(self, text: str) -> dict:
        desktop_command = self._simple_desktop_command(text)
        if desktop_command is not None:
            self._remember_plan(text, desktop_command)
            return desktop_command

        app_target = self._simple_open_app_target(text)
        if app_target is not None:
            plan = {
                "intent": "desktop_action",
                "response": f"Opening {app_target}.",
                "actions": [{
                    "type": "open_app",
                    "target": app_target,
                    "query": text,
                    "requires_confirmation": False,
                }],
            }
            self._remember_plan(text, plan)
            return plan

        simple_open = self._simple_open_target(text)
        if simple_open is not None:
            name, destination = simple_open
            if name == "__unknown__":
                plan = {
                    "intent": "conversation",
                    "response": (
                        f"I don't recognize '{destination}' as a supported "
                        "website or app. Which website did you mean?"
                    ),
                    "actions": [],
                }
            else:
                plan = {
                    "intent": "desktop_action",
                    "response": f"Opening {name.title()} in your default browser.",
                    "actions": [{
                        "type": "open_url",
                        "target": destination,
                        "query": "",
                        "requires_confirmation": False,
                    }],
                }
            self._remember_plan(text, plan)
            return plan

        system_prompt = (
            "You are Magic Arrow, a helpful local desktop voice assistant. "

            "You receive recent conversation history with each request. "
            "Use it to understand context and follow-up instructions. "
            "Understand references such as it, that, those, again, "
            "the previous one, and do the same. "
            "Do not ask the user to repeat information already present "
            "in the conversation. "
            "Do not treat an unrelated new request as a continuation. "

            "First identify the user's intent, then fill the response "
            "and actions fields. "

            "For a QUESTION, answer directly using your existing "
            "knowledge. Never merely repeat or rephrase the question. "
            "Do not invent facts. If information requires live verification, "
            "say that briefly. "

            "For CONVERSATION, reply naturally and contextually. "

            "For DESKTOP_ACTION, do not claim an action has already "
            "happened. Give a short acknowledgement and describe "
            "the action in the actions array. "

            "Use unsupported only when the request cannot be represented "
            "by the supported action types. "

            "Split every distinct desktop operation into its own action, "
            "preserving order. "
            "Use open_app only for these supported applications: "
            + ", ".join(supported_app_names())
            + ". The target must be exactly the app name. "
            "Never invent macOS bundle IDs, package IDs, executable names, or paths. "
            "If the user did not clearly name one of these supported apps, do not "
            "create an open_app action. "
            "Use open_url for browser navigation and put the complete "
            "URL in target. "
            "When the user mentions a recognizable website by name, "
            "infer that they want to open it in their default browser. "
            "Do not require the user to explicitly say browser or website. "
            "Use search_web when the user wants information searched "
            "rather than a particular website opened. "
            "Never put a website name in the query field of open_app. "
            "Use mouse_move or mouse_click with integer x and y coordinates ONLY when the user explicitly supplies coordinates. Never invent coordinates, including (0, 0). For a named UI control, use click_element or type_into_element with its exact accessible name; if the name is uncertain, inspect the window or ask the user. Use scroll with a signed integer amount, type_text with text only when the user clearly requests typing, press_key with key, or hotkey with keys. Use inspect_windows to list visible app windows, inspect_window with a window title to list accessible controls. Never turn action words such as click, type, scroll, or move into website names. Website navigation requires a clear website-opening intent. Never guess screen coordinates or UI labels. Use none when there is no desktop action. "

            "Opening an allowlisted local app and navigating to a website "
            "explicitly requested by the user do not require confirmation. "
            "Require confirmation for consequential actions such as "
            "sending, deleting, purchasing, or posting. "

            "Keep every response concise, normally 30 to 40 words maximum. "
            "Do not reveal reasoning. "
            "Do not invent missing action targets. "
            "Return only one valid JSON object matching the supplied schema. "
            "Never include Markdown, headings, </think>, explanations, or any text "
            "outside that JSON object. "
            "For open_url, target must contain only the destination URL, with no "
            "surrounding text, punctuation, or formatting. "
            "If the user simply asks to open a known website by name, use its "
            "homepage URL only. Do not invent video IDs, playlists, query strings, "
            "or fragments unless explicitly requested."
        )

        messages = [
            {"role": "system", "content": system_prompt},
            *self._conversation_history,
            {
                "role": "user",
                "content": (
                    "Understand and respond to this user message. "
                    "Use the recent conversation when relevant. "
                    "Return only the required structured fields. "
                    "/no_think\n\n"
                    + text
                ),
            },
        ]

        payload = {
            "model": self.model,
            "stream": False,
            "format": PLAN_SCHEMA,
            "think": False,
            "messages": messages,
            "options": {
                "temperature": 0.1,
                # Discourage repetitive loops while keeping enough room for JSON.
                "repeat_penalty": 1.15,
                "repeat_last_n": 128,
                "num_predict": 320,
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
            raise RuntimeError(
                f"Ollama HTTP {exc.code}: {detail[:500]}"
            ) from exc

        except urllib.error.URLError as exc:
            raise RuntimeError(
                "Cannot reach Ollama at "
                f"{self.host}. Make sure the Ollama server is running."
            ) from exc

        message = result.get("message", {})
        content = message.get("content", "")

        if result.get("done_reason") == "length":
            generated = result.get("eval_count", "unknown")
            raise RuntimeError(
                "Qwen reached the 320-token output limit before completing "
                f"the plan (generated tokens: {generated}). "
                "No action was executed; please try again."
            )

        if not content:
            raise RuntimeError("Ollama returned an empty response.")

        # Qwen may append its end-of-thinking marker after an otherwise
        # complete JSON object. Ignore that known trailing artifact only.
        # Do not repair malformed JSON or alter text inside a JSON string.
        candidate = content.strip()
        think_marker = "</think>"
        if think_marker in candidate:
            candidate = candidate.split(think_marker, 1)[0].rstrip()

        try:
            decoder = json.JSONDecoder()
            plan, end_index = decoder.raw_decode(candidate)

            # Reject any other trailing content instead of guessing what
            # the model intended.
            if candidate[end_index:].strip():
                raise RuntimeError(
                    "Qwen returned extra text after the JSON object: "
                    f"{candidate[end_index:end_index + 120]!r}"
                )

        except json.JSONDecodeError as exc:
            raise RuntimeError(
                "Qwen returned invalid JSON. Raw response begins: "
                f"{content[:400]!r}"
            ) from exc

        self._validate_plan(plan)

        self._remember_plan(text, plan)

        return plan

    @staticmethod
    def _validate_plan(plan: object) -> None:
        if not isinstance(plan, dict):
            raise RuntimeError("The AI plan must be a JSON object.")

        if set(plan) != {"intent", "response", "actions"}:
            raise RuntimeError("The AI plan contains unexpected or missing fields.")

        if plan.get("intent") not in {
            "desktop_action",
            "question",
            "conversation",
            "unsupported",
        }:
            raise RuntimeError("The AI plan contains an unknown intent.")

        if not isinstance(plan.get("response"), str):
            raise RuntimeError("The AI plan is missing its response.")

        actions = plan.get("actions")
        if not isinstance(actions, list):
            raise RuntimeError("The AI plan is missing its actions list.")

        allowed = {
            "open_app",
            "open_url",
            "play_media",
            "search_web",
            "none",
            "mouse_move",
            "mouse_click",
            "scroll",
            "type_text",
            "press_key",
            "hotkey",
            "inspect_windows",
            "inspect_window",
            "click_element",
            "type_into_element",
        }

        for action in actions:
            if not isinstance(action, dict):
                raise RuntimeError("The AI plan contains an invalid action.")

            required_fields = {"type", "target", "query", "requires_confirmation"}
            allowed_fields = required_fields | {"x", "y", "button", "clicks", "amount", "text", "key", "keys", "name", "window"}
            if not required_fields.issubset(action) or not set(action).issubset(allowed_fields):
                raise RuntimeError("An action contains unexpected or missing fields.")

            if action.get("type") not in allowed:
                raise RuntimeError("The AI plan contains an invalid action type.")

            if not all(
                isinstance(action.get(key), str)
                for key in ("target", "query")
            ):
                raise RuntimeError(
                    "An action has invalid target or query fields."
                )

            if not isinstance(action.get("requires_confirmation"), bool):
                raise RuntimeError(
                    "An action is missing its confirmation flag."
                )

            if action["type"] in {"mouse_move", "mouse_click"} and not all(
                isinstance(action.get(key), int) and not isinstance(action.get(key), bool)
                for key in ("x", "y")
            ):
                raise RuntimeError(f"{action['type']} requires integer x and y coordinates.")

            if action["type"] == "scroll" and (
                not isinstance(action.get("amount"), int) or isinstance(action.get("amount"), bool)
                or not -10 <= action["amount"] <= 10 or action["amount"] == 0
            ):
                raise RuntimeError("scroll requires an integer amount from -10 to 10.")

            if action["type"] in {"type_text", "type_into_element"} and not isinstance(action.get("text"), str):
                raise RuntimeError(f"{action['type']} requires a text string.")
            if action["type"] in {"click_element", "type_into_element"} and not isinstance(action.get("name"), str):
                raise RuntimeError(f"{action['type']} requires an element name.")
            if action["type"] == "inspect_window" and not isinstance(action.get("window"), str):
                raise RuntimeError("inspect_window requires a window title.")
            if action["type"] == "inspect_windows" and action.get("window"):
                raise RuntimeError("inspect_windows does not accept a window title.")
            if action["type"] == "press_key" and not isinstance(action.get("key"), str):
                raise RuntimeError("press_key requires a key string.")
            if action["type"] == "hotkey" and not isinstance(action.get("keys"), list):
                raise RuntimeError("hotkey requires a list of keys.")

            if action["type"] == "open_url":
                target = action["target"]
                parsed = urlparse(target)

                if (
                    not target
                    or target != target.strip()
                    or len(target) > 512
                    or any(char.isspace() for char in target)
                    or any(char in target for char in '<>\\\"{}|^\x60')
                    or not target.startswith(("https://", "http://"))
                    or not parsed.hostname
                    or parsed.username is not None
                    or parsed.password is not None
                ):
                    raise RuntimeError(
                        f"Qwen generated an invalid URL: {target[:150]!r}"
                    )

                try:
                    parsed.port
                except ValueError as exc:
                    raise RuntimeError(
                        f"Qwen generated a URL with an invalid port: {target[:150]!r}"
                    ) from exc

                # Opening a website is ordinary navigation and should not
                # be blocked by a model-generated confirmation flag.
                action["requires_confirmation"] = False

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
