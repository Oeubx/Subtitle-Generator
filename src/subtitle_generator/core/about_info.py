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
