from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlparse


class ActionExecutor:
    """Execute a small allowlist of safe Windows desktop actions."""

    _APP_ALIASES = {
        "edge": "edge",
        "microsoft edge": "edge",
        "browser": "edge",
        "notepad": "notepad",
        "calculator": "calculator",
        "calc": "calculator",
        "whatsapp": "whatsapp",
        "whats app": "whatsapp",
    }

    def execute_plan(self, plan: dict) -> list[str]:
        """Execute supported actions in order and return human-readable outcomes."""
        outcomes = []
        for action in plan.get("actions", []):
            action_type = action.get("type")

            if action_type in {"none", None}:
                continue

            # Local app launching is restricted to the explicit allowlist.
            # Unknown model-generated names (including package/bundle IDs)
            # are rejected and never sent to the operating system.
            if action_type == "open_app":
                target = str(action.get("target", ""))
                key = " ".join(target.strip().casefold().split())
                if key not in self._APP_ALIASES:
                    outcomes.append(
                        f"Skipped open_app: '{target}' is not a supported app."
                    )
                    continue
                try:
                    outcomes.append(self._open_app(target))
                except (OSError, ValueError, RuntimeError) as exc:
                    outcomes.append(f"Could not execute open_app: {exc}")
                continue

            if action.get("requires_confirmation", False):
                outcomes.append(f"Skipped {action_type}: confirmation is required.")
                continue

            try:
                if action_type == "open_url":
                    outcomes.append(self._open_url(action.get("target", "")))
                else:
                    outcomes.append(
                        f"Not executed: {action_type} is not supported yet."
                    )
            except (OSError, ValueError, RuntimeError) as exc:
                outcomes.append(f"Could not execute {action_type}: {exc}")

        return outcomes

    def _open_app(self, target: str) -> str:
        key = " ".join(str(target).strip().casefold().split())
        app = self._APP_ALIASES.get(key)
        if app is None:
            raise ValueError(f"'{target}' is not on the allowed app list.")

        if app == "edge":
            edge = self._find_edge()
            if edge is not None:
                subprocess.Popen([str(edge)])
            elif os.name == "nt":
                os.startfile("microsoft-edge:")
            else:
                raise RuntimeError("Microsoft Edge could not be located.")
            return "Opened Microsoft Edge."

        if app == "whatsapp":
            if os.name != "nt":
                raise RuntimeError("WhatsApp desktop launching is supported on Windows.")
            try:
                os.startfile("whatsapp:")
            except OSError as exc:
                raise RuntimeError(
                    "WhatsApp could not be launched. Install the WhatsApp "
                    "desktop app from Microsoft Store, or use WhatsApp Web."
                ) from exc
            return "Opened WhatsApp."

        executable = "notepad.exe" if app == "notepad" else "calc.exe"
        if os.name == "nt":
            subprocess.Popen([executable])
        else:
            located = shutil.which(executable)
            if located is None:
                raise RuntimeError(f"{executable} is only available on Windows.")
            subprocess.Popen([located])
        label = "Notepad" if app == "notepad" else "Calculator"
        return f"Opened {label}."

    def _open_url(self, target: str) -> str:
        url = str(target).strip()
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("Only complete http:// or https:// URLs are allowed.")

        edge = self._find_edge()
        if edge is not None:
            subprocess.Popen([str(edge), url])
        elif os.name == "nt":
            os.startfile("microsoft-edge:" + url)
        else:
            raise RuntimeError("Microsoft Edge could not be located.")
        return f"Opened {url} in Microsoft Edge."

    @staticmethod
    def _find_edge() -> Path | None:
        candidates = []
        for variable in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
            base = os.environ.get(variable)
            if base:
                candidates.append(
                    Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
                )

        # Windows registry covers custom installation locations.
        if os.name == "nt":
            try:
                import winreg

                key_path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe"
                for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                    try:
                        with winreg.OpenKey(hive, key_path) as key:
                            registered, _ = winreg.QueryValueEx(key, None)
                            candidates.append(Path(registered))
                    except OSError:
                        continue
            except ImportError:
                pass

        for candidate in candidates:
            if candidate.is_file():
                return candidate
        return None
