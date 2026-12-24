"""Centralized About screen metadata and placeholder links.

Update these constants when publishing the repository or adding creator links.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from subtitle_generator import __version__


def load_env_map(env_path: Path | None = None) -> dict[str, str]:
    """Load key=value pairs from a local .env file without external dependencies."""
    target = env_path or (Path(__file__).resolve().parents[3] / ".env")
    values: dict[str, str] = {}
    if target.exists() and target.is_file():
        for raw_line in target.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key:
                values[key] = val
    return values


_ENV = load_env_map()


def _cfg(key: str, default: str) -> str:
    return os.environ.get(key) or _ENV.get(key) or default


@dataclass(frozen=True)
class SocialLink:
    label: str
    url: str
    handle: str


APP_NAME = "Subtitle Generator"
APP_VERSION = __version__
APP_TAGLINE = (
    "100% offline PC/laptop desktop app for generating, editing, checking, "
    "styling, and translating subtitles for VLC Media Player and video editors."
)

REPOSITORY_URL = _cfg("SG_REPOSITORY_URL", "https://github.com/your-username/Subtitle-Generator")
REPOSITORY_LABEL = "GitHub Repository (Placeholder)"

CREATOR_NAME = _cfg("SG_CREATOR_NAME", "Creator Name (Placeholder)")
CREATOR_BIO = _cfg(
    "SG_CREATOR_BIO",
    "Built for both movie watchers who want zero-hassle VLC subtitles and "
    "video editors who need custom typography and frame-accurate timings.",
)

CREATOR_SOCIALS: tuple[SocialLink, ...] = (
    SocialLink(label="GitHub", url=_cfg("SG_SOCIAL_GITHUB", "https://github.com/your-username"), handle="@your-username"),
    SocialLink(label="Portfolio", url=_cfg("SG_SOCIAL_PORTFOLIO", "https://your-portfolio.example.com"), handle="your-portfolio.example.com"),
    SocialLink(label="LinkedIn", url=_cfg("SG_SOCIAL_LINKEDIN", "https://linkedin.com/in/your-profile"), handle="in/your-profile"),
    SocialLink(label="X / Twitter", url=_cfg("SG_SOCIAL_X", "https://x.com/your-handle"), handle="@your-handle"),
    SocialLink(label="Email", url=_cfg("SG_SOCIAL_EMAIL", "mailto:hello@example.com"), handle="hello@example.com"),
)

TECH_CREDITS: tuple[str, ...] = (
    "PySide6 (Qt 6) — Native Desktop UI",
    "faster-whisper & CTranslate2 — Offline Speech-to-Text",
    "Argos Translate — Strictly Offline Multi-Language Translation",
    "PyAV (FFmpeg) — Bundled MKV/MP4 Audio Decoding",
)

DEFAULT_ENGINE_SUMMARY = (
    "100% Offline Processing: Transcription, translation, consistency checks, and styling "
    "run locally on your PC/laptop with zero cloud APIs or internet required."
)
DEFAULT_BASE_MODEL_DETAILS = (
    "Initial Base Model: faster-whisper 'small' (~480 MB, int8 CPU / float16 CUDA) for Balanced "
    "default transcription, alongside 'tiny' (~75 MB) and 'base' (~145 MB) for Fast mode."
)

LATEST_UPDATE_VERSION = "v1.1.0"
LATEST_UPDATE_NOTES: tuple[str, ...] = (
    "Accessible accuracy upgrades: silence-aware chunking, glossary hints, and uncertain-cue navigation.",
    "Safe isolated uninstaller and centralized offline model/package management.",
    "UI/UX polish across HOME, ADD, EDIT, and ABOUT with bounded dropdowns and green-check indicators.",
)
GOOGLE_DRIVE_EXE_LABEL = "Download Standalone .exe (Google Drive)"
GOOGLE_DRIVE_EXE_URL = _cfg(
    "SG_GOOGLE_DRIVE_EXE_URL",
    "https://drive.google.com/drive/folders/your-google-drive-folder-placeholder",
)
