#!/usr/bin/env python3
"""
Gemini Live real-time audio + screen + desktop-control assistant for Omarchy Linux.
Uses PipeWire (parec/pacat) for zero-dependency low-latency PCM audio streaming
and google-genai Live API for native bidirectional voice + tool calling.
"""

from __future__ import annotations

import argparse
import asyncio
import io
import json
import os
import shlex
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from PIL import Image
from google import genai
from google.genai import types

CONFIG_DIR = Path.home() / ".config" / "gemini-voice"
CONFIG_FILE = CONFIG_DIR / "config.json"
STATE_DIR = Path.home() / ".local" / "state" / "gemini-voice"
STATE_FILE = STATE_DIR / "state.json"
USAGE_FILE = STATE_DIR / "usage.json"
PID_FILE = STATE_DIR / "pid"
LOG_FILE = STATE_DIR / "assistant.log"

DEFAULT_CONFIG: dict[str, Any] = {
    "api_key": "",
    "model": "gemini-live-1",
    "fallback_models": [
        "gemini-2.5-flash-native-audio-preview-12-2025",
        "gemini-2.5-flash-native-audio-preview-09-2025",
    ],
    "voice": "Kore",
    "echo_guard": True,
    "daily_token_budget": 250000,
    "screen_share_on_start": False,
    "screen_fps": 0.5,
    "enable_google_search": True,
    "system_instruction": (
        "You are a fast, friendly, concise real-time voice assistant running on the user's "
        "Omarchy Linux (Hyprland) desktop. Speak naturally in short, conversational sentences "
        "suitable for audio: avoid markdown, bullet points, code blocks, or reading raw URLs aloud. "
        "You can control the user's Samsung Frame TV directly using the control_samsung_tv tool "
        "(volume up/down with repeat count, mute, pause/play, navigation, home/back/source, "
        "power on/off, art mode, rotate, cast screen to TV, status), and you can search and "
        "instantly play any movie or TV show on their Samsung TV's Nuvio app using "
        "play_on_tv_nuvio(query), open any movie or TV show on their laptop's Nuvio "
        "Desktop app (Workspace 6) using play_on_laptop_nuvio(query), or check their "
        "Nuvio Continue Watching / Library list using get_nuvio_continue_watching(). "
        "You can also control YouTube Music, Brainrot mode, Study mode, and ring their phone via "
        "control_personal_actions, see their screen via see_screen, and control Hyprland/shell "
        "commands via your other tools. Always execute requested TV or desktop actions immediately "
        "without asking for confirmation unless it is destructive."
    ),
}


def load_config() -> dict[str, Any]:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if not CONFIG_FILE.exists():
        CONFIG_FILE.write_text(json.dumps(DEFAULT_CONFIG, indent=2) + "\n")
        try:
            os.chmod(CONFIG_FILE, 0o600)
        except OSError:
            pass
        return dict(DEFAULT_CONFIG)
    try:
        user_cfg = json.loads(CONFIG_FILE.read_text())
    except Exception:
        user_cfg = {}
    merged = dict(DEFAULT_CONFIG)
    merged.update(user_cfg)
    return merged


def notify(title: str, body: str, timeout_ms: int = 3500) -> None:
    try:
        subprocess.Popen(
            ["omarchy-notification-send", "-t", str(timeout_ms), title, body],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


class UsageTracker:
    """Tracks daily Gemini Live token & time usage (resets midnight Pacific, UTC-8) with 70%/90% alerts."""

    def __init__(self, budget: int) -> None:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        self.budget = max(10000, int(budget or 250000))
        self.session_reported_tokens = 0
        self.data = self._load()

    @staticmethod
    def _today_pt() -> str:
        # Google AI Studio resets daily free-tier quotas at midnight UTC-8
        return time.strftime("%Y-%m-%d", time.gmtime(time.time() - 8 * 3600))

    def _load(self) -> dict[str, Any]:
        today = self._today_pt()
        if USAGE_FILE.exists():
            try:
                d = json.loads(USAGE_FILE.read_text())
                if d.get("day") == today:
                    return d
            except Exception:
                pass
        d = {
            "day": today,
            "tokens": 0,
            "sessions": 0,
            "notified_70": False,
            "notified_90": False,
        }
        self._save(d)
        return d

    def _save(self, d: dict[str, Any]) -> None:
        try:
            USAGE_FILE.write_text(json.dumps(d, indent=2) + "\n")
        except OSError:
            pass

    def _ensure_today(self) -> None:
        today = self._today_pt()
        if self.data.get("day") != today:
            self.data = {
                "day": today,
                "tokens": 0,
                "sessions": 0,
                "notified_70": False,
                "notified_90": False,
            }
            self.session_reported_tokens = 0

    def note_session_start(self) -> None:
        self._ensure_today()
        self.session_reported_tokens = 0
        self.data["sessions"] = int(self.data.get("sessions", 0)) + 1
        self._save(self.data)

    def add_session_cumulative(self, total_session_tokens: int) -> None:
        self._ensure_today()
        if total_session_tokens > self.session_reported_tokens:
            delta = total_session_tokens - self.session_reported_tokens
            self.session_reported_tokens = total_session_tokens
            self.data["tokens"] = int(self.data.get("tokens", 0)) + delta
            self._check_thresholds()
            self._save(self.data)

    def add_fallback_tokens(self, delta: int) -> None:
        self._ensure_today()
        if delta > 0:
            self.data["tokens"] = int(self.data.get("tokens", 0)) + delta
            self._check_thresholds()
            self._save(self.data)

    def _check_thresholds(self) -> None:
        pct = self.pct()
        tok_k = self.data["tokens"] / 1000.0
        bud_k = self.budget / 1000.0
        if pct >= 90 and not self.data.get("notified_90"):
            self.data["notified_90"] = True
            self.data["notified_70"] = True
            notify(
                "Gemini Voice — 90% Daily Limit",
                f"Used ~{tok_k:.1f}k / {bud_k:.0f}k tokens today (~{self.mins_left()} min left).",
                6000,
            )
        elif pct >= 70 and not self.data.get("notified_70"):
            self.data["notified_70"] = True
            notify(
                "Gemini Voice — 70% Daily Limit",
                f"Used ~{tok_k:.1f}k / {bud_k:.0f}k tokens today (~{self.mins_left()} min left).",
                5000,
            )

    def pct(self) -> int:
        self._ensure_today()
        return min(100, int(round((int(self.data.get("tokens", 0)) * 100.0) / self.budget)))

    def mins_left(self) -> int:
        rem = max(0, self.budget - int(self.data.get("tokens", 0)))
        # ~2000 tokens/min for typical bidirectional audio
        return int(round(rem / 2000.0))

    def snapshot(self) -> dict[str, Any]:
        self._ensure_today()
        return {
            "usage_tokens": int(self.data.get("tokens", 0)),
            "usage_budget": self.budget,
            "usage_pct": self.pct(),
            "usage_mins_left": self.mins_left(),
        }


class StateTracker:
    def __init__(self, usage: UsageTracker | None = None) -> None:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        self._last_flush = 0.0
        snap = usage.snapshot() if usage else {
            "usage_tokens": 0,
            "usage_budget": 250000,
            "usage_pct": 0,
            "usage_mins_left": 125,
        }
        self.data: dict[str, Any] = {
            "running": False,
            "status": "idle",
            "muted": False,
            "screen_share": False,
            "model": "",
            "voice": "",
            "last_user": "",
            "last_assistant": "",
            "last_tool": "",
            "error": "",
            **snap,
            "updated_at": time.time(),
        }
        self._flush(force=True)

    def update(self, force: bool = True, **kwargs: Any) -> None:
        self.data.update(kwargs)
        self.data["updated_at"] = time.time()
        self._flush(force=force)

    def _flush(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and (now - self._last_flush) < 0.25:
            return
        self._last_flush = now
        try:
            STATE_FILE.write_text(json.dumps(self.data))
        except OSError:
            pass


def capture_screen_jpeg(max_width: int = 1280, quality: int = 72) -> bytes:
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
        tmp_path = tf.name
    try:
        subprocess.run(["grim", tmp_path], check=True, timeout=5)
        with Image.open(tmp_path) as img:
            img = img.convert("RGB")
            if img.width > max_width:
                ratio = max_width / float(img.width)
                img = img.resize((max_width, int(img.height * ratio)), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=quality, optimize=True)
            return buf.getvalue()
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def build_tools(enable_google_search: bool) -> list[types.Tool]:
    declarations = [
        types.FunctionDeclaration(
            name="see_screen",
            description=(
                "Capture a fresh screenshot of the user's current desktop and send it into "
                "your visual context. Call this whenever the user asks about what is on their "
                "screen, asks you to read something visible, or needs visual context."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {},
            },
        ),
        types.FunctionDeclaration(
            name="get_desktop_state",
            description="Get the currently focused Hyprland window, active workspace, and list of open windows.",
            parameters={
                "type": "OBJECT",
                "properties": {},
            },
        ),
        types.FunctionDeclaration(
            name="open_app_or_url",
            description="Open a web URL in the default browser or launch a desktop application.",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "target": {
                        "type": "STRING",
                        "description": "URL (https://...) or executable/app command to launch.",
                    }
                },
                "required": ["target"],
            },
        ),
        types.FunctionDeclaration(
            name="switch_workspace_or_focus",
            description="Switch to a Hyprland workspace number or focus an open window matching a title/class substring.",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "workspace": {
                        "type": "INTEGER",
                        "description": "Workspace number (e.g. 1-9) to switch to.",
                    },
                    "window_match": {
                        "type": "STRING",
                        "description": "Case-insensitive substring of a window title or app class to focus.",
                    },
                },
            },
        ),
        types.FunctionDeclaration(
            name="run_shell_command",
            description=(
                "Execute a bash command on the user's Omarchy Linux machine and return stdout/stderr. "
                "Useful for omarchy commands (e.g. 'omarchy reminder 10 \"Tea\"', 'omarchy theme set ...'), "
                "checking files, git status, system info, or scripts."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "command": {
                        "type": "STRING",
                        "description": "Bash command to run.",
                    }
                },
                "required": ["command"],
            },
        ),
        types.FunctionDeclaration(
            name="type_or_copy_text",
            description="Copy text to the Wayland clipboard or type it directly into the currently focused window.",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "text": {"type": "STRING", "description": "Text to copy or type."},
                    "mode": {
                        "type": "STRING",
                        "description": "'copy' (default, uses wl-copy) or 'type' (uses wtype).",
                    },
                },
                "required": ["text"],
            },
        ),
        types.FunctionDeclaration(
            name="get_nuvio_continue_watching",
            description=(
                "List the user's Nuvio Continue Watching and saved Library movies/shows (with "
                "season/episode progress and IDs). Call this if the user asks what they were "
                "watching or wants to resume a show."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {},
            },
        ),
        types.FunctionDeclaration(
            name="play_on_laptop_nuvio",
            description=(
                "Search for a movie or TV show (checking the user's Nuvio Continue Watching "
                "and Library first) and immediately open it in the Nuvio Desktop app on the "
                "user's laptop (Workspace 6). Use this whenever the user asks to play or open "
                "a show/movie on their laptop or computer (not the TV)."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "query": {
                        "type": "STRING",
                        "description": "Title of the movie or TV show to open on the laptop.",
                    },
                    "media_type": {
                        "type": "STRING",
                        "description": "Optional: 'series' or 'movie'. Pass this when you know whether it's a TV show or movie.",
                    },
                },
                "required": ["query"],
            },
        ),
        types.FunctionDeclaration(
            name="play_on_tv_nuvio",
            description=(
                "Search for a movie or TV show and immediately open and play it on the user's "
                "Samsung TV Nuvio app. Use this whenever the user asks to put a show or movie "
                "on the TV (e.g. 'Play Severance on the TV', 'Put Dune on TV')."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "query": {
                        "type": "STRING",
                        "description": "Title of the movie or TV show to play.",
                    },
                    "media_type": {
                        "type": "STRING",
                        "description": "Optional: 'movie' or 'series'. Omit to search both.",
                    },
                },
                "required": ["query"],
            },
        ),
        types.FunctionDeclaration(
            name="control_samsung_tv",
            description=(
                "Control the user's Samsung Frame TV remote and casting. "
                "Use action='key' with a Samsung key name (KEY_VOLUP, KEY_VOLDOWN, KEY_MUTE, "
                "KEY_PLAYPAUSE, KEY_STOP, KEY_REWIND, KEY_FF, KEY_UP, KEY_DOWN, KEY_LEFT, "
                "KEY_RIGHT, KEY_ENTER, KEY_RETURN, KEY_HOME, KEY_SOURCE, KEY_CHUP, KEY_CHDOWN, "
                "KEY_GUIDE, KEY_CAPTION, KEY_INFO, KEY_MENU, KEY_EXIT, KEY_POWER), and optional "
                "repeat (1-15) for pressing volume/arrows multiple times. "
                "Or use action='wake' (turn TV on), 'power_off' (hold power 3s to turn fully off), "
                "'art_mode' (toggle Art/TV mode), 'rotate' (rotate portrait/landscape), "
                "'status' (check TV state), or 'cast' (toggle casting laptop screen to TV)."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "action": {
                        "type": "STRING",
                        "description": "One of: 'key', 'wake', 'power_off', 'art_mode', 'rotate', 'status', 'cast'.",
                    },
                    "key": {
                        "type": "STRING",
                        "description": "Samsung key name when action='key', e.g. 'KEY_VOLUP', 'KEY_MUTE', 'KEY_PLAYPAUSE', 'KEY_HOME', 'KEY_RETURN', 'KEY_UP', 'KEY_ENTER'.",
                    },
                    "repeat": {
                        "type": "INTEGER",
                        "description": "Number of times to press the key (1 to 15, default 1). Useful for volume up/down or arrow navigation.",
                    },
                },
                "required": ["action"],
            },
        ),
        types.FunctionDeclaration(
            name="control_personal_actions",
            description=(
                "Trigger the user's personal desktop shortcuts: YouTube Music playback "
                "('ytm_play_pause', 'ytm_next', 'ytm_prev'), toggle Brainrot TikTok sidebar "
                "('toggle_brainrot'), toggle Study Mode ('toggle_study_mode'), or ring their "
                "connected phone ('ring_phone')."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "action": {
                        "type": "STRING",
                        "description": "One of: 'ytm_play_pause', 'ytm_next', 'ytm_prev', 'toggle_brainrot', 'toggle_study_mode', 'ring_phone'.",
                    }
                },
                "required": ["action"],
            },
        ),
        types.FunctionDeclaration(
            name="set_volume",
            description="Control system audio volume on PipeWire.",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "action": {
                        "type": "STRING",
                        "description": "One of: 'up', 'down', 'mute', 'unmute', 'toggle_mute', 'set'.",
                    },
                    "percent": {
                        "type": "INTEGER",
                        "description": "Target volume 0-100 when action is 'set' (or step percent for up/down).",
                    },
                },
                "required": ["action"],
            },
        ),
    ]

    tools: list[types.Tool] = [types.Tool(function_declarations=declarations)]
    if enable_google_search:
        tools.append(types.Tool(google_search=types.GoogleSearch()))
    return tools


async def execute_tool(name: str, args: dict[str, Any], session: Any, state: StateTracker) -> dict[str, Any]:
    state.update(status="thinking", last_tool=name)
    try:
        if name == "see_screen":
            jpeg = await asyncio.to_thread(capture_screen_jpeg)
            await session.send_realtime_input(
                media=types.Blob(data=jpeg, mime_type="image/jpeg")
            )
            return {"ok": True, "message": "Fresh screenshot attached to visual context."}

        if name == "get_desktop_state":
            def _fetch() -> dict[str, Any]:
                active = json.loads(subprocess.check_output(["hyprctl", "activewindow", "-j"], text=True, timeout=5))
                clients = json.loads(subprocess.check_output(["hyprctl", "clients", "-j"], text=True, timeout=5))
                windows = [
                    {
                        "workspace": c.get("workspace", {}).get("id"),
                        "class": c.get("class", ""),
                        "title": (c.get("title", "") or "")[:80],
                    }
                    for c in clients
                    if c.get("mapped")
                ]
                return {
                    "active_window": {
                        "workspace": active.get("workspace", {}).get("id"),
                        "class": active.get("class", ""),
                        "title": (active.get("title", "") or "")[:100],
                    },
                    "open_windows": windows[:25],
                }
            return await asyncio.to_thread(_fetch)

        if name == "open_app_or_url":
            target = str(args.get("target", "")).strip()
            if not target:
                return {"ok": False, "error": "Empty target"}
            if target.startswith(("http://", "https://")):
                subprocess.Popen(["xdg-open", target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                subprocess.Popen(
                    ["hyprctl", "dispatch", "exec", target],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            return {"ok": True, "launched": target}

        if name == "switch_workspace_or_focus":
            ws = args.get("workspace")
            match = str(args.get("window_match", "") or "").strip().lower()
            if ws is not None:
                subprocess.run(["hyprctl", "dispatch", "workspace", str(int(ws))], check=True, timeout=5)
                return {"ok": True, "workspace": int(ws)}
            if match:
                clients = json.loads(subprocess.check_output(["hyprctl", "clients", "-j"], text=True, timeout=5))
                for c in clients:
                    hay = f"{c.get('class', '')} {c.get('title', '')}".lower()
                    if match in hay and c.get("address"):
                        subprocess.run(
                            ["hyprctl", "dispatch", "focuswindow", f"address:{c['address']}"],
                            check=True,
                            timeout=5,
                        )
                        return {"ok": True, "focused": c.get("title") or c.get("class")}
                return {"ok": False, "error": f"No open window matching '{match}'"}
            return {"ok": False, "error": "Provide workspace or window_match"}

        if name == "run_shell_command":
            cmd = str(args.get("command", "")).strip()
            if not cmd:
                return {"ok": False, "error": "Empty command"}
            proc = await asyncio.create_subprocess_exec(
                "bash", "-lc", cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                out_b, err_b = await asyncio.wait_for(proc.communicate(), timeout=15.0)
            except asyncio.TimeoutError:
                proc.kill()
                return {"ok": False, "error": "Command timed out after 15 seconds."}
            stdout = out_b.decode("utf-8", errors="replace").strip()[:3000]
            stderr = err_b.decode("utf-8", errors="replace").strip()[:1000]
            return {"ok": proc.returncode == 0, "exit_code": proc.returncode, "stdout": stdout, "stderr": stderr}

        if name == "type_or_copy_text":
            text = str(args.get("text", ""))
            mode = str(args.get("mode", "copy") or "copy").lower()
            if mode == "type":
                subprocess.run(["wtype", text], check=True, timeout=5)
                return {"ok": True, "mode": "type"}
            p = subprocess.Popen(["wl-copy"], stdin=subprocess.PIPE)
            p.communicate(text.encode("utf-8"), timeout=5)
            return {"ok": True, "mode": "copy"}

        if name == "get_nuvio_continue_watching":
            proc = await asyncio.create_subprocess_exec(
                str(Path.home() / ".local/bin/nuvio-quick"), "--list-local",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            out_b, _ = await asyncio.wait_for(proc.communicate(), timeout=5.0)
            out = out_b.decode("utf-8", errors="replace").strip()
            try:
                return json.loads(out) if out else {"ok": False, "items": []}
            except Exception:
                return {"ok": False, "error": out[:300]}

        if name == "play_on_laptop_nuvio":
            query = str(args.get("query", "")).strip()
            mtype = str(args.get("media_type", "") or "").strip().lower()
            if not query:
                return {"ok": False, "error": "Provide a movie or show title."}
            argv = [str(Path.home() / ".local/bin/nuvio-quick"), "--query"]
            if mtype in ("movie", "series"):
                argv.extend(["--type", mtype])
            argv.append(query)
            proc = await asyncio.create_subprocess_exec(
                *argv,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            out_b, err_b = await asyncio.wait_for(proc.communicate(), timeout=12.0)
            out = out_b.decode("utf-8", errors="replace").strip()
            try:
                return json.loads(out) if out else {"ok": proc.returncode == 0}
            except Exception:
                return {"ok": proc.returncode == 0, "stdout": out[:500], "stderr": err_b.decode("utf-8", errors="replace").strip()[:300]}

        if name == "play_on_tv_nuvio":
            query = str(args.get("query", "")).strip()
            mtype = str(args.get("media_type", "") or "").strip().lower()
            if not query:
                return {"ok": False, "error": "Provide a movie or show title."}
            argv = [str(Path.home() / ".local/bin/tv-play"), "--query", query]
            if mtype in ("movie", "series"):
                argv.extend(["--type", mtype])
            proc = await asyncio.create_subprocess_exec(
                *argv,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            out_b, err_b = await asyncio.wait_for(proc.communicate(), timeout=12.0)
            out = out_b.decode("utf-8", errors="replace").strip()
            try:
                return json.loads(out) if out else {"ok": proc.returncode == 0}
            except Exception:
                return {"ok": proc.returncode == 0, "stdout": out[:500], "stderr": err_b.decode("utf-8", errors="replace").strip()[:300]}

        if name == "control_samsung_tv":
            tv_ctl = str(
                Path.home()
                / ".config/omarchy/plugins/io.github.surreptitiousfabric.omarchy-frame/bin/frame-controller"
            )
            action = str(args.get("action", "")).lower().strip()
            key = str(args.get("key", "")).upper().strip()
            repeat = max(1, min(15, int(args.get("repeat") or 1)))

            if action == "cast":
                subprocess.Popen(
                    [str(Path.home() / ".local/bin/tv-stream")],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return {"ok": True, "action": "cast"}

            async def _run_tv(argv: list[str]) -> dict[str, Any]:
                proc = await asyncio.create_subprocess_exec(
                    tv_ctl, *argv,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                out_b, err_b = await asyncio.wait_for(proc.communicate(), timeout=12.0)
                out = out_b.decode("utf-8", errors="replace").strip()
                err = err_b.decode("utf-8", errors="replace").strip()
                try:
                    return json.loads(out) if out else {"ok": proc.returncode == 0, "stderr": err}
                except Exception:
                    return {"ok": proc.returncode == 0, "stdout": out[:1000], "stderr": err[:500]}

            if action == "key":
                if not key:
                    return {"ok": False, "error": "Provide a Samsung key like KEY_VOLUP or KEY_MUTE."}
                if not key.startswith("KEY_"):
                    key = "KEY_" + key
                last_res: dict[str, Any] = {"ok": True}
                for i in range(repeat):
                    last_res = await _run_tv(["key", key])
                    if not last_res.get("ok", True):
                        return last_res
                    if i + 1 < repeat:
                        await asyncio.sleep(0.12)
                return {"ok": True, "key": key, "repeat": repeat}
            if action == "wake":
                return await _run_tv(["wake"])
            if action == "power_off":
                return await _run_tv(["hold", "KEY_POWER", "3000"])
            if action == "art_mode":
                return await _run_tv(["key", "KEY_POWER"])
            if action == "rotate":
                return await _run_tv(["rotate"])
            if action == "status":
                return await _run_tv(["status"])
            return {"ok": False, "error": f"Unknown TV action '{action}'"}

        if name == "control_personal_actions":
            action = str(args.get("action", "")).lower().strip()
            ytm_map = {
                "ytm_play_pause": "http://127.0.0.1:26538/api/v1/toggle-play",
                "ytm_next": "http://127.0.0.1:26538/api/v1/next",
                "ytm_prev": "http://127.0.0.1:26538/api/v1/previous",
            }
            if action in ytm_map:
                proc = await asyncio.create_subprocess_exec(
                    "curl", "-sf", "-X", "POST", ytm_map[action],
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.PIPE,
                )
                _, err_b = await asyncio.wait_for(proc.communicate(), timeout=5.0)
                return {"ok": proc.returncode == 0, "action": action, "stderr": err_b.decode("utf-8", errors="replace").strip()}
            if action == "toggle_brainrot":
                subprocess.Popen([str(Path.home() / ".local/bin/brainrot-mode")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return {"ok": True, "action": action}
            if action == "toggle_study_mode":
                subprocess.Popen([str(Path.home() / ".local/bin/study-mode")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return {"ok": True, "action": action}
            if action == "ring_phone":
                dev = subprocess.check_output(["kdeconnect-cli", "-a", "--id-only"], text=True, timeout=5).strip().splitlines()
                if not dev:
                    return {"ok": False, "error": "No connected phone found via KDE Connect."}
                subprocess.run(["kdeconnect-cli", "-d", dev[0], "--ring"], check=True, timeout=5)
                return {"ok": True, "action": "ring_phone", "device": dev[0]}
            return {"ok": False, "error": f"Unknown personal action '{action}'"}

        if name == "set_volume":
            action = str(args.get("action", "")).lower()
            pct = args.get("percent")
            step = int(pct) if pct is not None else 5
            if action == "up":
                subprocess.run(["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", f"{step}%+"], check=True, timeout=5)
            elif action == "down":
                subprocess.run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{step}%-"], check=True, timeout=5)
            elif action == "mute":
                subprocess.run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "1"], check=True, timeout=5)
            elif action == "unmute":
                subprocess.run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"], check=True, timeout=5)
            elif action == "toggle_mute":
                subprocess.run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"], check=True, timeout=5)
            elif action == "set" and pct is not None:
                clamped = max(0, min(100, int(pct)))
                subprocess.run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{clamped}%"], check=True, timeout=5)
            else:
                return {"ok": False, "error": f"Unknown volume action '{action}'"}
            return {"ok": True, "action": action}

        return {"ok": False, "error": f"Unknown tool '{name}'"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


class AudioPlayer:
    """Streams 24kHz s16le mono PCM to PipeWire via pacat with instant barge-in reset."""

    def __init__(self) -> None:
        self.queue: asyncio.Queue[bytes | None] = asyncio.Queue()
        self._proc: asyncio.subprocess.Process | None = None
        self._task: asyncio.Task[None] | None = None
        self._closed = False
        self.playing_until: float = 0.0

    @property
    def is_playing(self) -> bool:
        return time.monotonic() < (self.playing_until + 0.35)

    async def start(self) -> None:
        await self._spawn()
        self._task = asyncio.create_task(self._writer_loop())

    async def _spawn(self) -> None:
        self._proc = await asyncio.create_subprocess_exec(
            "pacat",
            "--playback",
            "--rate=24000",
            "--channels=1",
            "--format=s16le",
            "--latency-msec=150",
            "--client-name=Gemini Voice",
            "--stream-name=Assistant",
            stdin=asyncio.subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    async def _writer_loop(self) -> None:
        while not self._closed:
            chunk = await self.queue.get()
            if chunk is None:
                break
            if self._proc is None or self._proc.returncode is not None or self._proc.stdin is None:
                await self._spawn()
            try:
                assert self._proc is not None and self._proc.stdin is not None
                self._proc.stdin.write(chunk)
                await self._proc.stdin.drain()
            except (BrokenPipeError, ConnectionResetError, OSError):
                await self._spawn()

    async def enqueue(self, pcm_bytes: bytes) -> None:
        if not self._closed and pcm_bytes:
            now = time.monotonic()
            # 24kHz * 2 bytes/sample = 48000 bytes/sec
            dur = len(pcm_bytes) / 48000.0
            self.playing_until = max(now, self.playing_until) + dur
            await self.queue.put(pcm_bytes)

    async def interrupt(self) -> None:
        """Immediately flush queued audio and restart pacat for crisp barge-in."""
        self.playing_until = 0.0
        while not self.queue.empty():
            try:
                self.queue.get_nowait()
            except asyncio.QueueEmpty:
                break
        if self._proc and self._proc.returncode is None:
            try:
                self._proc.terminate()
                await asyncio.wait_for(self._proc.wait(), timeout=0.3)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
        if not self._closed:
            await self._spawn()

    async def close(self) -> None:
        self._closed = True
        await self.queue.put(None)
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=1.0)
            except Exception:
                self._task.cancel()
        if self._proc and self._proc.returncode is None:
            try:
                self._proc.terminate()
                await asyncio.wait_for(self._proc.wait(), timeout=0.5)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass


async def run_session(args: argparse.Namespace) -> int:
    cfg = load_config()
    api_key = (
        args.api_key
        or os.environ.get("GEMINI_API_KEY")
        or os.environ.get("GOOGLE_API_KEY")
        or cfg.get("api_key", "")
    ).strip()

    usage = UsageTracker(int(cfg.get("daily_token_budget", 250000)))
    state = StateTracker(usage)

    if not api_key:
        msg = "No GEMINI_API_KEY set. Run 'gemini-voice set-key' or add it to ~/.config/gemini-voice/config.json."
        state.update(running=False, status="error", error=msg)
        notify("Gemini Voice", msg, 6000)
        print(msg, file=sys.stderr)
        return 1

    PID_FILE.write_text(str(os.getpid()))

    muted = False
    screen_share = bool(args.screen or cfg.get("screen_share_on_start", False))
    stop_event = asyncio.Event()

    loop = asyncio.get_running_loop()

    def _on_stop() -> None:
        stop_event.set()

    def _on_toggle_screen() -> None:
        nonlocal screen_share
        screen_share = not screen_share
        state.update(screen_share=screen_share)
        notify("Gemini Voice", "Screen sharing ON" if screen_share else "Screen sharing OFF", 2000)

    def _on_toggle_mute() -> None:
        nonlocal muted
        muted = not muted
        state.update(muted=muted)
        notify("Gemini Voice", "Mic muted" if muted else "Mic unmuted", 1800)

    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _on_stop)
    loop.add_signal_handler(signal.SIGUSR1, _on_toggle_screen)
    loop.add_signal_handler(signal.SIGUSR2, _on_toggle_mute)

    client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
    voice_name = args.voice or cfg.get("voice", "Kore")
    models_to_try = [args.model or cfg.get("model", "gemini-live-1")]
    for m in cfg.get("fallback_models", []):
        if m not in models_to_try:
            models_to_try.append(m)

    tools = build_tools(bool(cfg.get("enable_google_search", True)))

    live_config = types.LiveConnectConfig(
        response_modalities=[types.Modality.AUDIO],
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
            )
        ),
        system_instruction=types.Content(
            parts=[types.Part.from_text(text=cfg["system_instruction"])]
        ),
        tools=tools,
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
    )

    state.update(
        running=True,
        status="connecting",
        muted=muted,
        screen_share=screen_share,
        voice=voice_name,
        error="",
        last_tool="",
    )

    last_err: Exception | None = None
    player = AudioPlayer()
    mic_proc: asyncio.subprocess.Process | None = None

    try:
        for model_id in models_to_try:
            state.update(model=model_id, status="connecting")
            try:
                async with client.aio.live.connect(model=model_id, config=live_config) as session:
                    await player.start()
                    mic_proc = await asyncio.create_subprocess_exec(
                        "parec",
                        "--rate=16000",
                        "--channels=1",
                        "--format=s16le",
                        "--latency-msec=100",
                        "--client-name=Gemini Voice",
                        "--stream-name=Microphone",
                        stdout=asyncio.subprocess.PIPE,
                        stderr=subprocess.DEVNULL,
                    )
                    echo_guard = bool(cfg.get("echo_guard", True))
                    usage.note_session_start()
                    state.update(status="listening", error="", **usage.snapshot())
                    notify("Gemini Voice", f"Listening ({model_id})", 2200)

                    async def mic_loop() -> None:
                        assert mic_proc is not None and mic_proc.stdout is not None
                        frame_bytes = 3200  # exact 100ms of 16kHz s16le mono
                        while not stop_event.is_set():
                            try:
                                data = await mic_proc.stdout.readexactly(frame_bytes)
                            except asyncio.IncompleteReadError:
                                break
                            if muted or (echo_guard and player.is_playing):
                                continue
                            await session.send_realtime_input(
                                audio=types.Blob(data=data, mime_type="audio/pcm;rate=16000")
                            )

                    async def screen_loop() -> None:
                        interval = max(0.5, 1.0 / float(cfg.get("screen_fps", 0.5)))
                        while not stop_event.is_set():
                            if screen_share:
                                try:
                                    jpeg = await asyncio.to_thread(capture_screen_jpeg)
                                    await session.send_realtime_input(
                                        media=types.Blob(data=jpeg, mime_type="image/jpeg")
                                    )
                                except Exception:
                                    pass
                            try:
                                await asyncio.wait_for(stop_event.wait(), timeout=interval)
                            except asyncio.TimeoutError:
                                pass

                    async def recv_loop() -> None:
                        user_buf: list[str] = []
                        asst_buf: list[str] = []
                        while not stop_event.is_set():
                            async for response in session.receive():
                                if stop_event.is_set():
                                    break
                                um = getattr(response, "usage_metadata", None)
                                if um is not None:
                                    tot = getattr(um, "total_token_count", None)
                                    if isinstance(tot, int) and tot > 0:
                                        usage.add_session_cumulative(tot)
                                        state.update(force=False, **usage.snapshot())
                                sc = response.server_content
                                if sc is not None:
                                    if getattr(sc, "interrupted", False):
                                        await player.interrupt()
                                        asst_buf.clear()
                                        state.update(status="listening")

                                    in_tr = getattr(sc, "input_transcription", None)
                                    if in_tr and getattr(in_tr, "text", None):
                                        user_buf.append(in_tr.text)
                                        state.update(force=False, last_user="".join(user_buf).strip()[-240:])

                                    out_tr = getattr(sc, "output_transcription", None)
                                    if out_tr and getattr(out_tr, "text", None):
                                        asst_buf.append(out_tr.text)
                                        state.update(force=False, last_assistant="".join(asst_buf).strip()[-320:])

                                    if sc.model_turn and sc.model_turn.parts:
                                        for part in sc.model_turn.parts:
                                            if part.inline_data and part.inline_data.data:
                                                if state.data.get("status") != "speaking":
                                                    state.update(status="speaking")
                                                await player.enqueue(part.inline_data.data)

                                    if getattr(sc, "turn_complete", False):
                                        user_buf.clear()
                                        asst_buf.clear()
                                        state.update(status="listening")

                                if response.tool_call and response.tool_call.function_calls:
                                    fn_responses = []
                                    for fc in response.tool_call.function_calls:
                                        res = await execute_tool(fc.name, dict(fc.args or {}), session, state)
                                        fn_responses.append(
                                            types.FunctionResponse(
                                                name=fc.name,
                                                id=fc.id,
                                                response={"result": res},
                                            )
                                        )
                                    await session.send_tool_response(function_responses=fn_responses)

                    tasks = [
                        asyncio.create_task(mic_loop()),
                        asyncio.create_task(screen_loop()),
                        asyncio.create_task(recv_loop()),
                        asyncio.create_task(stop_event.wait()),
                    ]
                    done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                    for t in pending:
                        t.cancel()
                    await asyncio.gather(*pending, return_exceptions=True)
                    for t in done:
                        if not t.cancelled():
                            exc = t.exception()
                            if exc is not None:
                                raise exc
                    last_err = None
                    break
            except Exception as exc:
                last_err = exc
                if stop_event.is_set():
                    break
                # Try next fallback model if model not found / unsupported
                err_s = str(exc).lower()
                if any(k in err_s for k in ("not found", "unsupported", "invalid argument", "1008")):
                    continue
                raise

        if last_err is not None and not stop_event.is_set():
            err_msg = str(last_err)[:240]
            state.update(running=False, status="error", error=err_msg)
            notify("Gemini Voice Error", err_msg, 6000)
            print(f"Error: {last_err}", file=sys.stderr)
            return 1
        return 0
    finally:
        if mic_proc and mic_proc.returncode is None:
            try:
                mic_proc.terminate()
                await asyncio.wait_for(mic_proc.wait(), timeout=0.5)
            except Exception:
                try:
                    mic_proc.kill()
                except Exception:
                    pass
        await player.close()
        try:
            PID_FILE.unlink(missing_ok=True)
        except OSError:
            pass
        if state.data.get("status") != "error":
            state.update(running=False, status="idle", screen_share=False, muted=False, **usage.snapshot())


def main() -> int:
    parser = argparse.ArgumentParser(description="Gemini Live Voice Assistant")
    parser.add_argument("--screen", action="store_true", help="Enable continuous screen sharing on start")
    parser.add_argument("--model", default="", help="Override Gemini Live model ID")
    parser.add_argument("--voice", default="", help="Override prebuilt voice name")
    parser.add_argument("--api-key", default="", help="Override Gemini API key")
    args = parser.parse_args()
    return asyncio.run(run_session(args))


if __name__ == "__main__":
    raise SystemExit(main())
