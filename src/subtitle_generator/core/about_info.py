"""Centralized About screen metadata and placeholder links.

Update these constants when publishing the repository or adding creator links.
"""

from __future__ import annotations

from dataclasses import dataclass

from subtitle_generator import __version__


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

REPOSITORY_URL = "https://github.com/your-username/Subtitle-Generator"
REPOSITORY_LABEL = "GitHub Repository (Placeholder)"

CREATOR_NAME = "Creator Name (Placeholder)"
CREATOR_BIO = (
    "Built for both movie watchers who want zero-hassle VLC subtitles and "
    "video editors who need custom typography and frame-accurate timings."
)

CREATOR_SOCIALS: tuple[SocialLink, ...] = (
    SocialLink(label="GitHub", url="https://github.com/your-username", handle="@your-username"),
    SocialLink(label="Portfolio", url="https://your-portfolio.example.com", handle="your-portfolio.example.com"),
    SocialLink(label="LinkedIn", url="https://linkedin.com/in/your-profile", handle="in/your-profile"),
    SocialLink(label="X / Twitter", url="https://x.com/your-handle", handle="@your-handle"),
    SocialLink(label="Email", url="mailto:hello@example.com", handle="hello@example.com"),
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
GOOGLE_DRIVE_EXE_URL = "https://drive.google.com/drive/folders/your-google-drive-folder-placeholder"
