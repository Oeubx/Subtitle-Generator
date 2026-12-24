"""Cross-platform VLC Media Player discovery and launch helpers."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path


def find_vlc_executable() -> Path | None:
    """Locate the VLC Media Player binary on Windows, macOS, or Linux."""
    on_path = shutil.which("vlc")
    if on_path:
        return Path(on_path)

    candidates: list[Path] = []
    if sys.platform == "win32":
        candidates = [
            Path(r"C:\Program Files\VideoLAN\VLC\vlc.exe"),
            Path(r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe"),
        ]
    elif sys.platform == "darwin":
        candidates = [Path("/Applications/VLC.app/Contents/MacOS/VLC")]
    else:
        candidates = [Path("/usr/bin/vlc"), Path("/usr/local/bin/vlc")]

    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def launch_in_vlc(
    video_path: Path | str,
    subtitle_path: Path | str | None = None,
    *,
    vlc_executable: Path | None = None,
) -> bool:
    """Launch VLC playing video_path with an optional .srt/.ass subtitle file attached."""
    exe = vlc_executable or find_vlc_executable()
    if exe is None:
        return False

    cmd = [str(exe), str(Path(video_path))]
    if subtitle_path is not None:
        cmd.append(f"--sub-file={Path(subtitle_path)}")

    subprocess.Popen(cmd)
    return True
