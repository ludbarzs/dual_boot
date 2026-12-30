#!/usr/bin/env python3
"""
Gemini Live real-time audio + screen + desktop-control assistant for Omarchy Linux.
Uses PipeWire (parec/pacat) for zero-dependency low-latency PCM audio streaming
and google-genai Live API for native bidirectional voice + tool calling.
"""

from __future__ import annotations

import argparse
import array
import asyncio
import io
import json
import math
import os
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import wave
from collections import deque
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
    "backend": "auto",
    "api_key": "",
    "api_keys": [],
    "groq_api_key": "",
    "groq_model": "openai/gpt-oss-120b",
    "groq_vision_model": "meta-llama/llama-4-scout-17b-16e-instruct",
    "groq_stt_model": "whisper-large-v3-turbo",
    "groq_tts_voice": "en-US-AvaNeural",
    "model": "gemini-live-1",
    "fallback_models": [
        "gemini-2.5-flash-native-audio-preview-12-2025",
        "gemini-2.5-flash-native-audio-preview-09-2025",
    ],
    "voice": "Kore",
    "echo_guard": True,
    "idle_timeout_seconds": 30,
    "duck_volume_percent": 18,
    "daily_token_budget": 50000,
    "groq_daily_token_budget": 250000,
    "screen_share_on_start": False,
    "screen_fps": 0.5,
    "enable_google_search": True,
    "system_instruction": (
        "You are a fast, friendly, concise real-time voice assistant running on the user's "
        "Omarchy Linux (Hyprland) desktop. Always speak and respond in English only, even if "
        "background audio or transcription looks like another language. Speak naturally in short, "
        "conversational sentences suitable for audio: avoid markdown, bullet points, code blocks, "
        "or reading raw URLs aloud. "
        "You have direct tools for: "
        "1) Music & Video: play_youtube_music (search & play/queue on YouTube Music), "
        "youtube_search_or_play (search or play YouTube videos in Firefox OR on the Samsung TV), "
        "play_on_tv_nuvio / play_on_laptop_nuvio / get_nuvio_continue_watching, "
        "and control_samsung_tv (remote keys, volume, power, art mode, cast). "
        "2) Audio & Bluetooth: set_volume, control_audio_output (switch speakers/headphones/Bluetooth), "
        "and control_bluetooth (list/connect/disconnect/pair devices). "
        "3) Phone (KDE Connect): phone_actions (battery, push current browser URL, send clipboard/text, ring, "
        "import_photos to import the latest N photos from phone and open the OneDrive folder picker). "
        "4) Productivity & School: productivity_tools (reminders, pomodoro, read/add/complete Todo items), "
        "and search_school_notes (search & open notes in ~/OneDrive/School). "
        "5) Desktop & System: see_screen, get_desktop_state, manage_window (close/fullscreen/float/move), "
        "switch_workspace_or_focus, open_app_or_url, control_system (brightness, night light, power profile, "
        "OneDrive status, lock, sleep, switch to Windows), control_personal_actions (YTM play/pause/skip, "
        "Brainrot mode, Study mode), type_or_copy_text, run_shell_command, and stop_assistant (when the "
        "user says 'leave', 'bye', 'goodbye', 'stop listening', or 'turn off'). "
        "Execute requested actions immediately without asking for confirmation, EXCEPT ask first before "
        "destructive/reboot actions like switch_to_windows or sleep."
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
    """Tracks daily token & time usage (resets midnight Pacific, UTC-8) with 70%/90% alerts."""

    def __init__(self, budget: int, field: str = "tokens") -> None:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        self.budget = max(10000, int(budget or 50000))
        self.field = field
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
            self.data[self.field] = int(self.data.get(self.field, 0)) + delta
            self._check_thresholds()
            self._save(self.data)

    def _check_thresholds(self) -> None:
        pct = self.pct()
        tok_k = int(self.data.get(self.field, 0)) / 1000.0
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
        return min(100, int(round((int(self.data.get(self.field, 0)) * 100.0) / self.budget)))

    def mins_left(self) -> int:
        rem = max(0, self.budget - int(self.data.get(self.field, 0)))
        # Groq turn-based requests include tool schemas (~10k tokens/active min); Gemini Live is ~2k/min
        per_min = 10000.0 if self.field == "groq_tokens" else 2000.0
        return int(round(rem / per_min))

    def snapshot(self) -> dict[str, Any]:
        self._ensure_today()
        return {
            "usage_tokens": int(self.data.get(self.field, 0)),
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
            "audio_level": 0.0,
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
        if not force and (now - self._last_flush) < 0.09:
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
        types.FunctionDeclaration(
            name="play_youtube_music",
            description=(
                "Search YouTube Music (Pear Desktop) for a song, artist, or album and immediately "
                "play it, play it next, or add it to the queue."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "query": {
                        "type": "STRING",
                        "description": "Song, artist, or album to search for.",
                    },
                    "mode": {
                        "type": "STRING",
                        "description": "One of: 'play_now' (default), 'play_next', 'queue'.",
                    },
                },
                "required": ["query"],
            },
        ),
        types.FunctionDeclaration(
            name="youtube_search_or_play",
            description=(
                "Search YouTube and play the top matching video in Firefox (Workspace 1) OR on the "
                "Samsung TV (YouTube / TizenTube), open the YouTube search results page, or list top 5 results."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "query": {
                        "type": "STRING",
                        "description": "Video topic, title, channel, or YouTube URL to search/play.",
                    },
                    "mode": {
                        "type": "STRING",
                        "description": "One of: 'play' (default, opens top video on laptop Firefox), 'play_tv' (plays on Samsung TV YouTube/TizenTube), 'search' (opens search page), 'list' (returns top 5 titles without opening).",
                    },
                },
                "required": ["query"],
            },
        ),
        types.FunctionDeclaration(
            name="control_audio_output",
            description="List PipeWire audio output devices (speakers, headphones, Bluetooth, HDMI) or switch the active output device.",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "action": {
                        "type": "STRING",
                        "description": "One of: 'list', 'switch'.",
                    },
                    "device_match": {
                        "type": "STRING",
                        "description": "Case-insensitive substring of the target device name (e.g. 'headphones', 'speaker', 'airpods', 'hdmi', 'bluetooth').",
                    },
                },
                "required": ["action"],
            },
        ),
        types.FunctionDeclaration(
            name="control_bluetooth",
            description="List paired Bluetooth devices, connect or disconnect a paired device by name, or scan and pair a new Bluetooth device.",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "action": {
                        "type": "STRING",
                        "description": "One of: 'list', 'connect', 'disconnect', 'scan_and_pair'.",
                    },
                    "device_name": {
                        "type": "STRING",
                        "description": "Case-insensitive name (or partial name) of the Bluetooth device.",
                    },
                },
                "required": ["action"],
            },
        ),
        types.FunctionDeclaration(
            name="control_system",
            description=(
                "Control laptop hardware & system settings: screen brightness ('brightness_up', "
                "'brightness_down', 'brightness_set' with value 1-100), night light ('toggle_nightlight'), "
                "power profile ('power_profile' with value 'performance', 'balanced', or 'power-saver'), "
                "OneDrive sync status ('onedrive_status'), lock screen ('lock'), sleep ('sleep'), "
                "or reboot into Windows ('switch_to_windows' — ALWAYS ask user to confirm first!)."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "action": {
                        "type": "STRING",
                        "description": "One of: 'brightness_up', 'brightness_down', 'brightness_set', 'toggle_nightlight', 'power_profile', 'onedrive_status', 'lock', 'sleep', 'switch_to_windows'.",
                    },
                    "value": {
                        "type": "STRING",
                        "description": "Optional value: brightness percent (1-100) or power profile ('performance', 'balanced', 'power-saver').",
                    },
                },
                "required": ["action"],
            },
        ),
        types.FunctionDeclaration(
            name="phone_actions",
            description=(
                "Interact with the user's paired phone via KDE Connect: check phone battery ('battery'), "
                "send the active browser tab URL to phone ('push_url'), send current clipboard text/image "
                "to phone ('send_clipboard'), send specific text to phone ('send_text'), ring phone ('ring'), "
                "or import the latest N photos from the phone and prompt where to save them in OneDrive "
                "('import_photos' with optional count, e.g. 3)."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "action": {
                        "type": "STRING",
                        "description": "One of: 'battery', 'push_url', 'send_clipboard', 'send_text', 'ring', 'import_photos'.",
                    },
                    "text": {
                        "type": "STRING",
                        "description": "Text or URL to send when action is 'send_text'.",
                    },
                    "count": {
                        "type": "INTEGER",
                        "description": "Number of latest photos to import from the phone when action is 'import_photos' (e.g. 3). Omit to prompt for the count.",
                    },
                },
                "required": ["action"],
            },
        ),
        types.FunctionDeclaration(
            name="productivity_tools",
            description=(
                "Manage reminders, Pomodoro timer, and the user's Todo list (~/OneDrive/School/Todo.md). "
                "Actions: 'set_reminder' (uses minutes + text), 'pomodoro_toggle', 'pomodoro_skip', "
                "'pomodoro_reset', 'pomodoro_status', 'todo_list', 'todo_add' (uses text + optional section "
                "'Today'/'School'/'Backlog'), 'todo_complete' (fuzzy-matches text to check off), 'todo_open'."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "action": {
                        "type": "STRING",
                        "description": "One of: 'set_reminder', 'pomodoro_toggle', 'pomodoro_skip', 'pomodoro_reset', 'pomodoro_status', 'todo_list', 'todo_add', 'todo_complete', 'todo_open'.",
                    },
                    "text": {
                        "type": "STRING",
                        "description": "Reminder message or todo item text.",
                    },
                    "minutes": {
                        "type": "INTEGER",
                        "description": "Delay in minutes for 'set_reminder'.",
                    },
                    "section": {
                        "type": "STRING",
                        "description": "Todo section for 'todo_add': 'Today' (default), 'School', or 'Backlog'.",
                    },
                },
                "required": ["action"],
            },
        ),
        types.FunctionDeclaration(
            name="search_school_notes",
            description=(
                "Search filenames and full-text contents of the user's school notes in ~/OneDrive/School "
                "(PDF, DOCX, PPTX, MD, TXT, etc.) and optionally open the best match maximized on Workspace 5."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "query": {
                        "type": "STRING",
                        "description": "Topic, keyword, or filename to search for.",
                    },
                    "open_first": {
                        "type": "BOOLEAN",
                        "description": "If true, immediately open the top matching file on Workspace 5.",
                    },
                },
                "required": ["query"],
            },
        ),
        types.FunctionDeclaration(
            name="manage_window",
            description="Manage the currently focused Hyprland window: close it, toggle fullscreen/maximize/float, or move it to another workspace.",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "action": {
                        "type": "STRING",
                        "description": "One of: 'close', 'fullscreen', 'maximize', 'float', 'move_to_workspace'.",
                    },
                    "workspace": {
                        "type": "INTEGER",
                        "description": "Target workspace number (1-10) when action is 'move_to_workspace'.",
                    },
                },
                "required": ["action"],
            },
        ),
        types.FunctionDeclaration(
            name="stop_assistant",
            description=(
                "Shut down and turn off the voice assistant immediately. Call this whenever the user "
                "says 'leave', 'bye', 'goodbye', 'stop listening', 'turn off', or 'shut down'."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {},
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

        if name == "play_youtube_music":
            query = str(args.get("query", "")).strip()
            mode = str(args.get("mode", "play_now") or "play_now").lower().strip()
            if not query:
                return {"ok": False, "error": "Provide a song, artist, or album to search."}

            def _ytm_play() -> dict[str, Any]:
                import importlib.machinery
                import importlib.util

                loader = importlib.machinery.SourceFileLoader(
                    "ytm_search_mod", str(Path.home() / ".local/bin/ytm-search")
                )
                spec = importlib.util.spec_from_loader(loader.name, loader)
                assert spec is not None
                mod = importlib.util.module_from_spec(spec)
                loader.exec_module(mod)

                try:
                    urllib.request.urlopen("http://127.0.0.1:26538/swagger", timeout=2.0)
                except Exception:
                    return {"ok": False, "error": "YouTube Music (Pear Desktop) isn't running on Workspace 10."}

                raw = mod.api_req("POST", "/search", {"query": query}, timeout=10.0)
                results = mod.extract_results(raw)
                if not results:
                    return {"ok": False, "error": f"No YouTube Music results found for '{query}'."}
                vid, label = results[0]
                if mode == "queue":
                    mod.add_to_queue(vid, label)
                elif mode == "play_next":
                    mod.play_next(vid, label)
                else:
                    mod.play_now(vid, label)
                return {"ok": True, "mode": mode, "track": label, "video_id": vid}

            return await asyncio.to_thread(_ytm_play)

        if name == "youtube_search_or_play":
            query = str(args.get("query", "")).strip()
            mode = str(args.get("mode", "play") or "play").lower().strip()
            if not query:
                return {"ok": False, "error": "Provide a YouTube search query."}

            if mode == "play_tv":
                proc = await asyncio.create_subprocess_exec(
                    str(Path.home() / ".local/bin/tv-yt"), "--query", query,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                out_b, err_b = await asyncio.wait_for(proc.communicate(), timeout=15.0)
                out = out_b.decode("utf-8", errors="replace").strip()
                try:
                    return json.loads(out) if out else {"ok": proc.returncode == 0}
                except Exception:
                    return {"ok": proc.returncode == 0, "stdout": out[:400], "stderr": err_b.decode("utf-8", errors="replace").strip()[:300]}

            def _yt_action() -> dict[str, Any]:
                search_url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(query)}"
                if mode == "search":
                    subprocess.Popen(
                        ["firefox", "--new-tab", search_url],
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        start_new_session=True,
                    )
                    subprocess.run(["hyprctl", "eval", "o.workspaces.focus(1)()"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return {"ok": True, "mode": "search", "url": search_url}

                count = 5 if mode == "list" else 1
                proc = subprocess.run(
                    ["yt-dlp", "--flat-playlist", "--dump-json", "--no-warnings", f"ytsearch{count}:{query}"],
                    text=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=12,
                )
                items = []
                for line in (proc.stdout or "").splitlines():
                    try:
                        it = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    vid = it.get("id")
                    title = (it.get("title") or "").strip()
                    if vid and title:
                        items.append({
                            "title": title,
                            "channel": (it.get("channel") or it.get("uploader") or "").strip(),
                            "url": f"https://www.youtube.com/watch?v={vid}",
                        })
                if not items:
                    return {"ok": False, "error": f"No YouTube videos found for '{query}'."}
                if mode == "list":
                    return {"ok": True, "results": items}
                top = items[0]
                subprocess.Popen(
                    ["firefox", "--new-tab", top["url"]],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
                subprocess.run(["hyprctl", "eval", "o.workspaces.focus(1)()"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return {"ok": True, "mode": "play", "video": top}

            return await asyncio.to_thread(_yt_action)

        if name == "control_audio_output":
            action = str(args.get("action", "list") or "list").lower().strip()
            match = str(args.get("device_match", "") or "").lower().strip()

            def _audio_out() -> dict[str, Any]:
                sinks = json.loads(subprocess.check_output(["pactl", "--format=json", "list", "sinks"], text=True, timeout=5))
                default_name = subprocess.check_output(["pactl", "get-default-sink"], text=True, timeout=5).strip()
                formatted = [
                    {
                        "name": s.get("name", ""),
                        "description": s.get("description", ""),
                        "default": s.get("name", "") == default_name,
                    }
                    for s in sinks
                ]
                if action == "list":
                    return {"ok": True, "sinks": formatted}
                if action == "switch":
                    if not match:
                        return {"ok": False, "error": "Provide device_match.", "sinks": formatted}
                    target = None
                    for s in formatted:
                        hay = f"{s['name']} {s['description']}".lower()
                        if match in hay:
                            target = s
                            break
                    if not target:
                        return {"ok": False, "error": f"No audio output matching '{match}'.", "sinks": formatted}
                    subprocess.run(["pactl", "set-default-sink", target["name"]], check=True, timeout=5)
                    # Move active streams to the newly selected sink
                    try:
                        inputs = json.loads(subprocess.check_output(["pactl", "--format=json", "list", "sink-inputs"], text=True, timeout=5))
                        for si in inputs:
                            subprocess.run(["pactl", "move-sink-input", str(si["index"]), target["name"]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
                    except Exception:
                        pass
                    return {"ok": True, "switched_to": target["description"] or target["name"]}
                return {"ok": False, "error": f"Unknown audio output action '{action}'"}

            return await asyncio.to_thread(_audio_out)

        if name == "control_bluetooth":
            action = str(args.get("action", "list") or "list").lower().strip()
            dev_name = str(args.get("device_name", "") or "").lower().strip()

            def _bt_devices(subcmd: list[str]) -> list[dict[str, str]]:
                out = subprocess.check_output(["bluetoothctl", *subcmd], text=True, stderr=subprocess.DEVNULL, timeout=6)
                devs = []
                for line in out.splitlines():
                    m = re.match(r"Device\s+([0-9A-Fa-f:]{17})\s+(.*)", line.strip())
                    if m:
                        devs.append({"mac": m.group(1), "name": m.group(2).strip()})
                return devs

            def _bt_action() -> dict[str, Any]:
                paired = _bt_devices(["devices", "Paired"]) or _bt_devices(["devices"])
                connected_macs = {d["mac"] for d in _bt_devices(["devices", "Connected"])}
                for d in paired:
                    d["connected"] = d["mac"] in connected_macs

                if action == "list":
                    return {"ok": True, "devices": paired}

                if action in ("connect", "disconnect"):
                    if not dev_name:
                        return {"ok": False, "error": "Provide device_name.", "devices": paired}
                    target = next((d for d in paired if dev_name in d["name"].lower()), None)
                    if not target:
                        return {"ok": False, "error": f"No paired Bluetooth device matching '{dev_name}'.", "devices": paired}
                    res = subprocess.run(
                        ["bluetoothctl", action, target["mac"]],
                        text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=12,
                    )
                    return {"ok": res.returncode == 0, "device": target["name"], "output": (res.stdout or "").strip()[-300:]}

                if action == "scan_and_pair":
                    subprocess.run(["bluetoothctl", "power", "on"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
                    subprocess.run(["bluetoothctl", "--timeout", "6", "scan", "on"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
                    all_devs = _bt_devices(["devices"])
                    if not dev_name:
                        return {"ok": True, "discovered": all_devs[:15]}
                    target = next((d for d in all_devs if dev_name in d["name"].lower()), None)
                    if not target:
                        return {"ok": False, "error": f"No device matching '{dev_name}' found during scan.", "discovered": all_devs[:10]}
                    subprocess.run(["bluetoothctl", "pair", target["mac"]], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=12)
                    subprocess.run(["bluetoothctl", "trust", target["mac"]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
                    res = subprocess.run(["bluetoothctl", "connect", target["mac"]], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=12)
                    return {"ok": res.returncode == 0, "paired_and_connected": target["name"], "output": (res.stdout or "").strip()[-300:]}

                return {"ok": False, "error": f"Unknown Bluetooth action '{action}'"}

            return await asyncio.to_thread(_bt_action)

        if name == "control_system":
            action = str(args.get("action", "")).lower().strip()
            val = str(args.get("value", "") or "").strip()

            def _sys_action() -> dict[str, Any]:
                if action == "brightness_up":
                    step = val if val.isdigit() else "10"
                    subprocess.run(["brightnessctl", "set", f"{step}%+"], check=True, timeout=5)
                    return {"ok": True, "action": action}
                if action == "brightness_down":
                    step = val if val.isdigit() else "10"
                    subprocess.run(["brightnessctl", "set", f"{step}%-"], check=True, timeout=5)
                    return {"ok": True, "action": action}
                if action == "brightness_set":
                    pct = max(1, min(100, int(val or 50)))
                    subprocess.run(["brightnessctl", "set", f"{pct}%"], check=True, timeout=5)
                    return {"ok": True, "brightness": pct}
                if action == "toggle_nightlight":
                    subprocess.run(["omarchy", "toggle", "nightlight"], check=True, timeout=5)
                    return {"ok": True, "action": action}
                if action == "power_profile":
                    prof = val.lower() or "balanced"
                    if prof not in ("performance", "balanced", "power-saver"):
                        return {"ok": False, "error": "Profile must be 'performance', 'balanced', or 'power-saver'."}
                    subprocess.run(["powerprofilesctl", "set", prof], check=True, timeout=5)
                    return {"ok": True, "power_profile": prof}
                if action == "onedrive_status":
                    active = subprocess.run(["systemctl", "--user", "is-active", "--quiet", "onedrive"]).returncode == 0
                    recent = subprocess.run(
                        ["journalctl", "--user", "-u", "onedrive", "-n", "6", "--no-pager", "-o", "cat"],
                        text=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5,
                    ).stdout.strip()
                    return {"ok": True, "service_active": active, "recent_logs": recent[-500:]}
                if action == "lock":
                    subprocess.Popen(["omarchy", "lock"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return {"ok": True, "action": "lock"}
                if action == "sleep":
                    subprocess.Popen(["systemctl", "suspend"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return {"ok": True, "action": "sleep"}
                if action == "switch_to_windows":
                    subprocess.Popen([str(Path.home() / ".local/bin/switch-to-windows")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return {"ok": True, "action": "switch_to_windows"}
                return {"ok": False, "error": f"Unknown system action '{action}'"}

            return await asyncio.to_thread(_sys_action)

        if name == "phone_actions":
            action = str(args.get("action", "")).lower().strip()
            text = str(args.get("text", "") or "").strip()
            count = args.get("count")

            def _phone() -> dict[str, Any]:
                if action == "import_photos":
                    cmd = ["foot", "--app-id=TUI.float", "-e", str(Path.home() / ".local/bin/phone-import")]
                    if count is not None and int(count) > 0:
                        cmd.append(str(int(count)))
                    subprocess.Popen(
                        cmd,
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        start_new_session=True,
                    )
                    return {
                        "ok": True,
                        "action": "import_photos",
                        "count": int(count) if count is not None and int(count) > 0 else "prompt",
                        "message": "Opened OneDrive folder picker for phone photo import.",
                    }
                if action == "push_url":
                    res = subprocess.run([str(Path.home() / ".local/bin/phone-push-url")], timeout=8)
                    return {"ok": res.returncode == 0, "action": "push_url"}
                if action == "send_clipboard":
                    res = subprocess.run([str(Path.home() / ".local/bin/phone-clipboard")], timeout=8)
                    return {"ok": res.returncode == 0, "action": "send_clipboard"}
                devs = subprocess.check_output(["kdeconnect-cli", "-a", "--id-only"], text=True, timeout=5).strip().splitlines()
                if not devs:
                    return {"ok": False, "error": "No reachable phone found via KDE Connect."}
                dev_id = devs[0].strip()
                if action == "ring":
                    subprocess.run(["kdeconnect-cli", "-d", dev_id, "--ring"], check=True, timeout=5)
                    return {"ok": True, "action": "ring"}
                if action == "send_text":
                    if not text:
                        return {"ok": False, "error": "Provide text to send."}
                    flag = "--share" if text.startswith(("http://", "https://")) else "--share-text"
                    subprocess.run(["kdeconnect-cli", "-d", dev_id, flag, text], check=True, timeout=5)
                    return {"ok": True, "sent": text[:120]}
                if action == "battery":
                    out = subprocess.check_output(
                        ["busctl", "--user", "get-property", "org.kde.kdeconnect", f"/modules/kdeconnect/devices/{dev_id}/battery", "org.kde.kdeconnect.device.battery", "charge", "isCharging"],
                        text=True, timeout=5,
                    ).splitlines()
                    charge = int(out[0].split()[1]) if len(out) >= 1 and out[0].startswith("i ") else -1
                    charging = (out[1].split()[1] == "true") if len(out) >= 2 and out[1].startswith("b ") else False
                    return {"ok": charge >= 0, "battery_percent": charge, "charging": charging}
                return {"ok": False, "error": f"Unknown phone action '{action}'"}

            return await asyncio.to_thread(_phone)

        if name == "productivity_tools":
            action = str(args.get("action", "")).lower().strip()
            text = str(args.get("text", "") or "").strip()
            minutes = int(args.get("minutes") or 0)
            section = str(args.get("section", "Today") or "Today").strip()
            todo_path = Path.home() / "OneDrive" / "School" / "Todo.md"

            def _prod() -> dict[str, Any]:
                if action == "set_reminder":
                    if minutes <= 0 or not text:
                        return {"ok": False, "error": "Provide minutes (>0) and reminder text."}
                    res = subprocess.run(["omarchy", "reminder", str(minutes), text], text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=8)
                    return {"ok": res.returncode == 0, "minutes": minutes, "text": text, "stdout": res.stdout.strip()}
                if action.startswith("pomodoro_"):
                    sub = action.split("_", 1)[1]
                    res = subprocess.run(["omarchy-shell", "community.pomodoro", sub], text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=6)
                    return {"ok": res.returncode == 0, "action": action, "output": (res.stdout or res.stderr).strip()}
                if action == "todo_open":
                    subprocess.Popen([str(Path.home() / ".local/bin/todo-float")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return {"ok": True, "action": "todo_open"}
                if action == "todo_list":
                    if not todo_path.exists():
                        return {"ok": True, "content": "Todo list is empty."}
                    return {"ok": True, "content": todo_path.read_text(encoding="utf-8", errors="ignore")[:2500]}
                if action == "todo_add":
                    if not text:
                        return {"ok": False, "error": "Provide todo item text."}
                    todo_path.parent.mkdir(parents=True, exist_ok=True)
                    content = todo_path.read_text(encoding="utf-8", errors="ignore") if todo_path.exists() else "# Todo\n\n## Today\n\n## School\n\n## Backlog\n"
                    lines = content.splitlines()
                    header = f"## {section}".lower()
                    inserted = False
                    for i, ln in enumerate(lines):
                        if ln.strip().lower() == header:
                            lines.insert(i + 1, f"- [ ] {text}")
                            inserted = True
                            break
                    if not inserted:
                        lines.extend(["", f"## {section}", f"- [ ] {text}"])
                    todo_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
                    return {"ok": True, "added": text, "section": section}
                if action == "todo_complete":
                    if not text or not todo_path.exists():
                        return {"ok": False, "error": "Provide todo text to mark complete."}
                    lines = todo_path.read_text(encoding="utf-8", errors="ignore").splitlines()
                    needle = text.lower()
                    for i, ln in enumerate(lines):
                        if "- [ ]" in ln and needle in ln.lower():
                            lines[i] = ln.replace("- [ ]", "- [x]", 1)
                            todo_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
                            return {"ok": True, "completed": lines[i].strip()}
                    return {"ok": False, "error": f"No open todo matching '{text}'."}
                return {"ok": False, "error": f"Unknown productivity action '{action}'"}

            return await asyncio.to_thread(_prod)

        if name == "search_school_notes":
            query = str(args.get("query", "")).strip()
            open_first = bool(args.get("open_first", False))
            if not query:
                return {"ok": False, "error": "Provide a search query."}

            def _school() -> dict[str, Any]:
                school_dir = Path.home() / "OneDrive" / "School"
                if not school_dir.is_dir():
                    school_dir = Path.home() / "OneDrive"
                q_low = query.lower()
                file_hits: list[str] = []
                for root_d, dirs, fns in os.walk(school_dir):
                    dirs[:] = [d for d in dirs if not d.startswith(".")]
                    for fn in fns:
                        if q_low in fn.lower():
                            file_hits.append(os.path.relpath(os.path.join(root_d, fn), school_dir))
                # Full-text search via existing school-grep cache
                grep_hits: list[str] = []
                try:
                    proc = subprocess.run(
                        [str(Path.home() / ".local/bin/school-grep"), "--query", query],
                        text=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=8,
                    )
                    for ln in (proc.stdout or "").splitlines()[:12]:
                        clean = re.sub(r"\x1b\[[0-9;]*m", "", ln).strip()
                        if clean:
                            grep_hits.append(clean[:180])
                except Exception:
                    pass

                best_rel = None
                if file_hits:
                    best_rel = file_hits[0]
                elif grep_hits:
                    best_rel = grep_hits[0].split(":", 1)[0]

                opened = None
                if open_first and best_rel:
                    full_path = str(school_dir / best_rel)
                    if os.path.exists(full_path):
                        subprocess.Popen(
                            [str(Path.home() / ".local/bin/school-find"), "--open", "", full_path],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            start_new_session=True,
                        )
                        opened = best_rel

                return {
                    "ok": bool(file_hits or grep_hits),
                    "filename_matches": file_hits[:8],
                    "content_matches": grep_hits[:8],
                    "opened": opened,
                }

            return await asyncio.to_thread(_school)

        if name == "manage_window":
            action = str(args.get("action", "")).lower().strip()
            ws = int(args.get("workspace") or 0)
            if action == "close":
                subprocess.run(["hyprctl", "dispatch", "killactive"], check=True, timeout=5)
            elif action == "fullscreen":
                subprocess.run(["hyprctl", "dispatch", "fullscreen", "0"], check=True, timeout=5)
            elif action == "maximize":
                subprocess.run(["hyprctl", "dispatch", "fullscreen", "1"], check=True, timeout=5)
            elif action == "float":
                subprocess.run(["hyprctl", "dispatch", "togglefloating"], check=True, timeout=5)
            elif action == "move_to_workspace" and ws > 0:
                subprocess.run(["hyprctl", "dispatch", "movetoworkspace", str(ws)], check=True, timeout=5)
            else:
                return {"ok": False, "error": f"Unknown window action '{action}'"}
            return {"ok": True, "action": action}

        return {"ok": False, "error": f"Unknown tool '{name}'"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


class AudioDucker:
    """Ducks all non-Gemini PipeWire playback streams while the assistant is active and restores them on exit."""

    def __init__(self, duck_percent: int = 18) -> None:
        self.duck_percent = max(0, min(100, int(duck_percent)))
        self._saved: dict[int, int] = {}

    def _list_inputs(self) -> list[dict[str, Any]]:
        try:
            out = subprocess.check_output(["pactl", "--format=json", "list", "sink-inputs"], text=True, timeout=3)
            data = json.loads(out)
            return data if isinstance(data, list) else []
        except Exception:
            return []

    @staticmethod
    def _extract_pct(si: dict[str, Any]) -> int:
        vol = si.get("volume") or {}
        for ch in vol.values():
            vp = str((ch or {}).get("value_percent", "")).strip().rstrip("%")
            if vp.isdigit():
                return int(vp)
        return 100

    def duck_all(self) -> None:
        if self.duck_percent >= 100:
            return
        for si in self._list_inputs():
            idx = si.get("index")
            if idx is None:
                continue
            props = si.get("properties") or {}
            app_name = str(props.get("application.name") or "")
            if app_name == "Gemini Voice":
                continue
            if idx not in self._saved:
                orig = self._extract_pct(si)
                if orig <= self.duck_percent:
                    continue
                self._saved[idx] = orig
                subprocess.run(
                    ["pactl", "set-sink-input-volume", str(idx), f"{self.duck_percent}%"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2,
                )

    def restore(self) -> None:
        for idx, orig in list(self._saved.items()):
            try:
                subprocess.run(
                    ["pactl", "set-sink-input-volume", str(idx), f"{orig}%"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2,
                )
            except Exception:
                pass
        self._saved.clear()


class AudioPlayer:
    """Streams 24kHz s16le mono PCM to PipeWire via pacat with instant barge-in reset."""

    def __init__(self) -> None:
        self.queue: asyncio.Queue[bytes | None] = asyncio.Queue()
        self._proc: asyncio.subprocess.Process | None = None
        self._task: asyncio.Task[None] | None = None
        self._closed = False
        self.playing_until: float = 0.0
        self.current_level: float = 0.0

    @property
    def is_playing(self) -> bool:
        if time.monotonic() < (self.playing_until + 0.35):
            return True
        self.current_level = 0.0
        return False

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
            samples = array.array("h")
            samples.frombytes(pcm_bytes)
            if samples:
                rms = math.sqrt(sum(s * s for s in samples) / len(samples))
                self.current_level = min(1.0, max(0.0, rms / 9000.0))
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


def build_groq_tools() -> list[dict[str, Any]]:
    """Convert Gemini function declarations into OpenAI/Groq tool schemas."""
    gemini_tools = build_tools(enable_google_search=False)
    out: list[dict[str, Any]] = []
    for decl in gemini_tools[0].function_declarations:
        params: dict[str, Any] = {"type": "object", "properties": {}}
        if decl.parameters:
            props = {}
            for pname, pschema in (decl.parameters.properties or {}).items():
                ptype = str(pschema.type).lower().split(".")[-1]
                props[pname] = {
                    "type": ptype if ptype in ("string", "integer", "number", "boolean", "array", "object") else "string",
                    "description": pschema.description or "",
                }
            params["properties"] = props
            if decl.parameters.required:
                params["required"] = list(decl.parameters.required)
        out.append({
            "type": "function",
            "function": {
                "name": decl.name,
                "description": decl.description or "",
                "parameters": params,
            },
        })
    return out


async def speak_edge_tts(text: str, voice: str, player: AudioPlayer) -> None:
    """Synthesize speech via edge-tts and stream 24kHz PCM into AudioPlayer."""
    import edge_tts

    clean = re.sub(r"[*_`#]", "", text).strip()
    if not clean:
        return
    comm = edge_tts.Communicate(clean, voice)
    mp3_buf = bytearray()
    async for chunk in comm.stream():
        if chunk.get("type") == "audio" and chunk.get("data"):
            mp3_buf.extend(chunk["data"])
    if not mp3_buf:
        return
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg", "-hide_banner", "-loglevel", "error",
        "-f", "mp3", "-i", "pipe:0",
        "-f", "s16le", "-ar", "24000", "-ac", "1", "pipe:1",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    pcm, _ = await proc.communicate(bytes(mp3_buf))
    if pcm:
        # Enqueue in 4800-byte (100ms) chunks so player.is_playing tracks smoothly
        for i in range(0, len(pcm), 4800):
            await player.enqueue(pcm[i:i + 4800])


async def run_groq_session(args: argparse.Namespace, cfg: dict[str, Any]) -> int:
    import base64
    from groq import AsyncGroq

    groq_key = (
        os.environ.get("GROQ_API_KEY")
        or cfg.get("groq_api_key", "")
    ).strip()
    usage = UsageTracker(int(cfg.get("groq_daily_token_budget", 250000)), field="groq_tokens")
    state = StateTracker(usage)

    if not groq_key:
        msg = "No GROQ_API_KEY set. Run 'gemini-voice set-groq-key' or add groq_api_key to ~/.config/gemini-voice/config.json."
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
        loop.create_task(player.interrupt())

    def _on_interrupt() -> None:
        loop.create_task(player.interrupt())
        state.update(status="listening")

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
    loop.add_signal_handler(signal.SIGHUP, _on_interrupt)
    loop.add_signal_handler(signal.SIGUSR1, _on_toggle_screen)
    loop.add_signal_handler(signal.SIGUSR2, _on_toggle_mute)

    client = AsyncGroq(api_key=groq_key)
    llm_model = cfg.get("groq_model", "openai/gpt-oss-120b")
    vision_model = cfg.get("groq_vision_model", "meta-llama/llama-4-scout-17b-16e-instruct")
    stt_model = cfg.get("groq_stt_model", "whisper-large-v3-turbo")
    tts_voice = cfg.get("groq_tts_voice", "en-US-AvaNeural")
    groq_tools = build_groq_tools()

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": cfg["system_instruction"]}
    ]

    ducker = AudioDucker(int(cfg.get("duck_volume_percent", 18)))
    player = AudioPlayer()
    mic_proc: asyncio.subprocess.Process | None = None

    state.update(
        running=True,
        status="connecting",
        muted=muted,
        screen_share=screen_share,
        model=llm_model,
        voice=tts_voice,
        error="",
        last_tool="",
    )

    try:
        await asyncio.to_thread(ducker.duck_all)
        await player.start()
        mic_proc = await asyncio.create_subprocess_exec(
            "parec",
            "--rate=16000",
            "--channels=1",
            "--format=s16le",
            "--latency-msec=40",
            "--client-name=Gemini Voice",
            "--stream-name=Microphone",
            stdout=asyncio.subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )

        echo_guard = bool(cfg.get("echo_guard", True))
        idle_timeout = float(cfg.get("idle_timeout_seconds", 30))
        speech_thresh = float(cfg.get("speech_rms_threshold", 550.0))
        last_activity = time.monotonic()
        busy = False

        usage.note_session_start()
        state.update(status="listening", error="", **usage.snapshot())
        notify("Gemini Voice (Groq)", f"Listening ({llm_model})", 2200)

        utterance_q: asyncio.Queue[bytes] = asyncio.Queue()
        active_turn_task: asyncio.Task[None] | None = None

        def _interrupt_turn() -> None:
            loop.create_task(player.interrupt())
            if active_turn_task is not None and not active_turn_task.done():
                active_turn_task.cancel()
            state.update(status="listening")

        loop.add_signal_handler(signal.SIGHUP, _interrupt_turn)

        async def mic_vad_loop() -> None:
            nonlocal last_activity
            import webrtcvad

            assert mic_proc is not None and mic_proc.stdout is not None
            vad = webrtcvad.Vad(3)  # Aggressive: filters ambient noise/music
            sub_bytes = 960  # 30ms at 16kHz s16le mono
            frame_bytes = sub_bytes * 3  # 90ms chunk
            pre_roll: deque[bytes] = deque(maxlen=4)
            recording = False
            speech_frames: list[bytes] = []
            real_speech_chunks = 0
            silence_count = 0
            noise_floor = 0.0

            while not stop_event.is_set():
                try:
                    data = await mic_proc.stdout.readexactly(frame_bytes)
                except asyncio.IncompleteReadError:
                    break
                if muted or (echo_guard and (player.is_playing or busy)):
                    pre_roll.clear()
                    if recording and real_speech_chunks >= 4:
                        await utterance_q.put(b"".join(speech_frames))
                    recording = False
                    speech_frames.clear()
                    real_speech_chunks = 0
                    silence_count = 0
                    lvl = player.current_level if (not muted and player.is_playing) else 0.0
                    state.update(force=False, audio_level=round(lvl, 3))
                    continue

                samples = array.array("h")
                samples.frombytes(data)
                rms = math.sqrt(sum(s * s for s in samples) / len(samples)) if samples else 0.0

                if noise_floor == 0.0:
                    noise_floor = rms

                vad_hits = 0
                for off in (0, sub_bytes, sub_bytes * 2):
                    if vad.is_speech(data[off:off + sub_bytes], 16000):
                        vad_hits += 1

                # Require strong speech (all 3 30ms frames when starting, >=2 once talking) + 2x noise floor
                needed_hits = 2 if recording else 3
                mult = 1.65 if recording else 2.0
                is_speech = (vad_hits >= needed_hits) and (rms >= max(600.0, noise_floor * mult))
                if not is_speech and not recording:
                    noise_floor = (noise_floor * 0.85) + (rms * 0.15)

                norm_lvl = min(1.0, max(0.0, (rms - noise_floor) / max(1800.0, noise_floor * 1.6)))
                if is_speech:
                    norm_lvl = max(0.25, norm_lvl)
                elif not recording:
                    norm_lvl = norm_lvl * 0.2
                state.update(force=False, audio_level=round(norm_lvl, 3))

                if is_speech:
                    last_activity = time.monotonic()
                    if not recording:
                        recording = True
                        speech_frames = list(pre_roll)
                        real_speech_chunks = 0
                    speech_frames.append(data)
                    real_speech_chunks += 1
                    silence_count = 0
                    if len(speech_frames) >= 220:  # ~20s max
                        await utterance_q.put(b"".join(speech_frames))
                        recording = False
                        speech_frames.clear()
                        real_speech_chunks = 0
                else:
                    if recording:
                        speech_frames.append(data)
                        silence_count += 1
                        if silence_count >= 10:  # ~0.9s trailing silence so mid-sentence pauses don't cut off
                            if real_speech_chunks >= 4:  # >= ~0.36s actual speech (ignores clicks/coughs)
                                await utterance_q.put(b"".join(speech_frames))
                            recording = False
                            speech_frames.clear()
                            real_speech_chunks = 0
                            silence_count = 0
                    else:
                        pre_roll.append(data)

        async def idle_and_duck_loop() -> None:
            nonlocal last_activity
            tick = 0
            while not stop_event.is_set():
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=1.0)
                    break
                except asyncio.TimeoutError:
                    pass
                tick += 1
                if tick % 2 == 0:
                    await asyncio.to_thread(ducker.duck_all)
                if player.is_playing or busy:
                    last_activity = time.monotonic()
                    continue
                if idle_timeout > 0 and (time.monotonic() - last_activity) >= idle_timeout:
                    notify("Gemini Voice", f"Stopped after {int(idle_timeout)}s of silence", 2200)
                    stop_event.set()
                    break

        async def handle_turn(pcm: bytes) -> None:
            nonlocal busy, last_activity
            busy = True
            last_activity = time.monotonic()
            try:
                wav_io = io.BytesIO()
                with wave.open(wav_io, "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(16000)
                    wf.writeframes(pcm)
                wav_bytes = wav_io.getvalue()

                tr = await client.audio.transcriptions.create(
                    file=("speech.wav", wav_bytes, "audio/wav"),
                    model=stt_model,
                    language="en",
                    response_format="json",
                )
                user_text = (getattr(tr, "text", "") or "").strip()
                if not user_text or user_text.lower() in (".", "thank you.", "you", "bye."):
                    state.update(status="listening")
                    return

                state.update(last_user=user_text[-240:], status="thinking")

                # Instant exit for exact "leave" / "goodbye" / "stop listening" commands
                norm_cmd = re.sub(r"[.!?,]+$", "", user_text.lower()).strip()
                if norm_cmd in ("leave", "goodbye", "bye", "stop listening", "shut down", "turn off"):
                    state.update(status="speaking", last_assistant="Bye!")
                    await speak_edge_tts("Bye!", tts_voice, player)
                    while player.is_playing and not stop_event.is_set():
                        await asyncio.sleep(0.08)
                    stop_event.set()
                    return

                if screen_share:
                    jpeg = await asyncio.to_thread(capture_screen_jpeg)
                    b64 = base64.b64encode(jpeg).decode("ascii")
                    messages.append({
                        "role": "user",
                        "content": [
                            {"type": "text", "text": user_text},
                            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                        ],
                    })
                    active_model = vision_model
                else:
                    messages.append({"role": "user", "content": user_text})
                    active_model = llm_model

                # Keep conversation history bounded
                if len(messages) > 25:
                    messages[:] = [messages[0]] + messages[-20:]

                reply_text = ""
                stop_after_reply = False
                for _ in range(5):
                    resp = await client.chat.completions.create(
                        model=active_model,
                        messages=messages,
                        tools=groq_tools if active_model == llm_model else None,
                        tool_choice="auto" if active_model == llm_model else None,
                        max_tokens=300,
                        temperature=0.4,
                    )
                    um = getattr(resp, "usage", None)
                    if um and getattr(um, "total_tokens", None):
                        usage.add_fallback_tokens(int(um.total_tokens))
                        state.update(force=False, **usage.snapshot())

                    choice = resp.choices[0].message
                    tcalls = getattr(choice, "tool_calls", None) or []
                    if tcalls:
                        messages.append({
                            "role": "assistant",
                            "content": choice.content or "",
                            "tool_calls": [
                                {
                                    "id": tc.id,
                                    "type": "function",
                                    "function": {
                                        "name": tc.function.name,
                                        "arguments": tc.function.arguments,
                                    },
                                }
                                for tc in tcalls
                            ],
                        })
                        for tc in tcalls:
                            fn_name = tc.function.name
                            try:
                                fn_args = json.loads(tc.function.arguments or "{}")
                            except Exception:
                                fn_args = {}
                            if fn_name == "stop_assistant":
                                res = {"ok": True, "stopping": True}
                                stop_after_reply = True
                            elif fn_name == "see_screen":
                                try:
                                    jpeg = await asyncio.to_thread(capture_screen_jpeg)
                                    b64 = base64.b64encode(jpeg).decode("ascii")
                                    vresp = await client.chat.completions.create(
                                        model=vision_model,
                                        messages=[{
                                            "role": "user",
                                            "content": [
                                                {"type": "text", "text": f"Describe what is currently on the user's screen concisely to help answer: {user_text}"},
                                                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                                            ],
                                        }],
                                        max_tokens=250,
                                    )
                                    res = {"ok": True, "screen_description": vresp.choices[0].message.content or ""}
                                except Exception as vex:
                                    desktop = await execute_tool("get_desktop_state", {}, None, state)
                                    res = {
                                        "ok": False,
                                        "error": f"Vision model unavailable ({str(vex)[:80]}). Desktop state instead:",
                                        "desktop_state": desktop,
                                    }
                            else:
                                res = await execute_tool(fn_name, fn_args, None, state)
                            messages.append({
                                "role": "tool",
                                "tool_call_id": tc.id,
                                "content": json.dumps(res),
                            })
                        active_model = llm_model
                        continue

                    reply_text = (choice.content or "").strip()
                    messages.append({"role": "assistant", "content": reply_text})
                    break

                if reply_text:
                    state.update(status="speaking", last_assistant=reply_text[-320:])
                    await speak_edge_tts(reply_text, tts_voice, player)
                    # Wait until playback finishes so echo_guard protects the mic
                    while player.is_playing and not stop_event.is_set():
                        await asyncio.sleep(0.1)
                if stop_after_reply:
                    stop_event.set()
                    return
                state.update(status="listening")
            except Exception as exc:
                err_s = str(exc)[:220]
                state.update(error=err_s)
                notify("Gemini Voice (Groq)", err_s, 4500)
            finally:
                busy = False
                last_activity = time.monotonic()

        async def turn_worker() -> None:
            nonlocal active_turn_task
            while not stop_event.is_set():
                try:
                    pcm = await asyncio.wait_for(utterance_q.get(), timeout=0.5)
                except asyncio.TimeoutError:
                    continue
                active_turn_task = asyncio.create_task(handle_turn(pcm))
                try:
                    await active_turn_task
                except asyncio.CancelledError:
                    pass
                finally:
                    active_turn_task = None

        tasks = [
            asyncio.create_task(mic_vad_loop()),
            asyncio.create_task(idle_and_duck_loop()),
            asyncio.create_task(turn_worker()),
            asyncio.create_task(stop_event.wait()),
        ]
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for t in pending:
            t.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        for t in done:
            if not t.cancelled() and t.exception() is not None:
                raise t.exception()  # type: ignore[misc]
        return 0
    except Exception as exc:
        err_msg = str(exc)[:240]
        state.update(running=False, status="error", error=err_msg)
        notify("Gemini Voice Error", err_msg, 6000)
        print(f"Error: {exc}", file=sys.stderr)
        return 1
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
        ducker.restore()
        try:
            PID_FILE.unlink(missing_ok=True)
        except OSError:
            pass
        if state.data.get("status") != "error":
            state.update(running=False, status="idle", screen_share=False, muted=False, **usage.snapshot())


async def run_session(args: argparse.Namespace) -> int:
    cfg = load_config()
    backend = str(cfg.get("backend", "auto") or "auto").lower().strip()
    has_groq = bool((os.environ.get("GROQ_API_KEY") or cfg.get("groq_api_key", "")).strip())
    if backend == "groq" or (backend == "auto" and has_groq):
        return await run_groq_session(args, cfg)
    keys_to_try: list[str] = []
    if args.api_key:
        keys_to_try.append(args.api_key.strip())
    else:
        for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
            v = os.environ.get(env_name, "").strip()
            if v and v not in keys_to_try:
                keys_to_try.append(v)
        for k in [cfg.get("api_key", "")] + list(cfg.get("api_keys", []) or []):
            ks = str(k or "").strip()
            if ks and ks not in keys_to_try:
                keys_to_try.append(ks)

    usage = UsageTracker(int(cfg.get("groq_daily_token_budget", 250000)), field="groq_tokens")
    state = StateTracker(usage)

    if not keys_to_try:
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
        loop.create_task(player.interrupt())

    def _on_interrupt() -> None:
        loop.create_task(player.interrupt())
        state.update(status="listening")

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
    loop.add_signal_handler(signal.SIGHUP, _on_interrupt)
    loop.add_signal_handler(signal.SIGUSR1, _on_toggle_screen)
    loop.add_signal_handler(signal.SIGUSR2, _on_toggle_mute)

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
    ducker = AudioDucker(int(cfg.get("duck_volume_percent", 18)))
    mic_proc: asyncio.subprocess.Process | None = None

    try:
        for key_idx, current_key in enumerate(keys_to_try):
            client = genai.Client(api_key=current_key, http_options={"api_version": "v1beta"})
            switched_to_next_key = False
            for model_id in models_to_try:
                state.update(model=model_id, status="connecting")
                try:
                    async with client.aio.live.connect(model=model_id, config=live_config) as session:
                        if key_idx > 0:
                            notify("Gemini Voice", f"Switched to backup API key #{key_idx + 1}", 3000)
                        await asyncio.to_thread(ducker.duck_all)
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
                    idle_timeout = float(cfg.get("idle_timeout_seconds", 30))
                    last_activity = time.monotonic()
                    executing_tool = False
                    usage.note_session_start()
                    state.update(status="listening", error="", **usage.snapshot())
                    notify("Gemini Voice", f"Listening ({model_id})", 2200)

                    async def mic_loop() -> None:
                        nonlocal last_activity
                        assert mic_proc is not None and mic_proc.stdout is not None
                        frame_bytes = 3200  # exact 100ms of 16kHz s16le mono
                        while not stop_event.is_set():
                            try:
                                data = await mic_proc.stdout.readexactly(frame_bytes)
                            except asyncio.IncompleteReadError:
                                break
                            if muted or (echo_guard and player.is_playing):
                                lvl = player.current_level if (not muted and player.is_playing) else 0.0
                                state.update(force=False, audio_level=round(lvl, 3))
                                continue
                            # Lightweight RMS check to reset 30s silence timer on user speech
                            samples = array.array("h")
                            samples.frombytes(data)
                            if samples:
                                rms = math.sqrt(sum(s * s for s in samples) / len(samples))
                                if rms > 500.0:
                                    last_activity = time.monotonic()
                                state.update(force=False, audio_level=round(min(1.0, rms / 10000.0), 3))
                            await session.send_realtime_input(
                                audio=types.Blob(data=data, mime_type="audio/pcm;rate=16000")
                            )

                    async def idle_and_duck_loop() -> None:
                        nonlocal last_activity
                        tick = 0
                        while not stop_event.is_set():
                            try:
                                await asyncio.wait_for(stop_event.wait(), timeout=1.0)
                                break
                            except asyncio.TimeoutError:
                                pass
                            tick += 1
                            if tick % 2 == 0:
                                await asyncio.to_thread(ducker.duck_all)
                            if player.is_playing or executing_tool:
                                last_activity = time.monotonic()
                                continue
                            if idle_timeout > 0 and (time.monotonic() - last_activity) >= idle_timeout:
                                notify("Gemini Voice", f"Stopped after {int(idle_timeout)}s of silence", 2200)
                                stop_event.set()
                                break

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
                        nonlocal last_activity, executing_tool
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
                                        last_activity = time.monotonic()
                                        await player.interrupt()
                                        asst_buf.clear()
                                        state.update(status="listening")

                                    in_tr = getattr(sc, "input_transcription", None)
                                    if in_tr and getattr(in_tr, "text", None):
                                        last_activity = time.monotonic()
                                        user_buf.append(in_tr.text)
                                        state.update(force=False, last_user="".join(user_buf).strip()[-240:])

                                    out_tr = getattr(sc, "output_transcription", None)
                                    if out_tr and getattr(out_tr, "text", None):
                                        last_activity = time.monotonic()
                                        asst_buf.append(out_tr.text)
                                        state.update(force=False, last_assistant="".join(asst_buf).strip()[-320:])

                                    if sc.model_turn and sc.model_turn.parts:
                                        for part in sc.model_turn.parts:
                                            if part.inline_data and part.inline_data.data:
                                                last_activity = time.monotonic()
                                                if state.data.get("status") != "speaking":
                                                    state.update(status="speaking")
                                                await player.enqueue(part.inline_data.data)

                                    if getattr(sc, "turn_complete", False):
                                        last_activity = time.monotonic()
                                        user_buf.clear()
                                        asst_buf.clear()
                                        state.update(status="listening")

                                if response.tool_call and response.tool_call.function_calls:
                                    executing_tool = True
                                    last_activity = time.monotonic()
                                    try:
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
                                    finally:
                                        executing_tool = False
                                        last_activity = time.monotonic()

                    tasks = [
                        asyncio.create_task(mic_loop()),
                        asyncio.create_task(idle_and_duck_loop()),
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
                    err_s = str(exc).lower()
                    if err_s.startswith("1000 ") or "received 1000" in err_s:
                        # Server closed WebSocket cleanly (e.g. session lifetime); exit cleanly without error popup
                        last_err = None
                        break
                    if any(k in err_s for k in ("quota", "exceeded", "429", "resource_exhausted", "1011", "api key", "permission")):
                        switched_to_next_key = True
                        break
                    # Try next fallback model if model not found / unsupported
                    if any(k in err_s for k in ("not found", "unsupported", "invalid argument", "1008")):
                        continue
                    break
            if last_err is None or stop_event.is_set() or not switched_to_next_key:
                break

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
        ducker.restore()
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
