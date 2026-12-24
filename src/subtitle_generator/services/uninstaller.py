"""Safe, isolated uninstaller and app-data cleanup for Subtitle Generator."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from subtitle_generator.core.settings import AppSettings, get_app_data_dir

_FORBIDDEN_NAME_MARKERS = (
    "python3",
    "programs\\python",
    "programs/python",
    "conda",
    "miniconda",
    "anaconda",
    "videolan",
    "vlc",
)
_USER_MEDIA_SUFFIXES = {".mkv", ".mp4", ".avi", ".mov", ".srt", ".ass", ".ssa", ".vtt"}


@dataclass(slots=True)
class UninstallTarget:
    """A single app-owned file or directory eligible for cleanup."""

    category: str
    label: str
    path: Path
    size_bytes: int
    exists: bool
    optional: bool = False
    default_selected: bool = True
    is_frozen_runtime: bool = False


@dataclass(slots=True)
class UninstallPlan:
    """Complete inspection of app-owned storage and runtime targets."""

    app_data_dir: Path
    targets: list[UninstallTarget] = field(default_factory=list)
    total_bytes: int = 0
    models_bytes: int = 0
    app_runtime_bytes: int = 0
    is_frozen: bool = False


@dataclass(slots=True)
class UninstallResult:
    """Outcome of executing an uninstall or cache-clear operation."""

    removed: list[Path] = field(default_factory=list)
    refused: list[tuple[Path, str]] = field(default_factory=list)
    errors: list[tuple[Path, str]] = field(default_factory=list)
    freed_bytes: int = 0
    scheduled_post_exit_cleanup: bool = False


def configure_isolated_argos_dir(app_data_dir: Path | None = None) -> Path:
    """Point Argos Translate package storage inside SubtitleGenerator/models/argos."""
    root = app_data_dir or get_app_data_dir()
    argos_dir = root / "models" / "argos"
    argos_dir.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("ARGOS_PACKAGES_DIR", str(argos_dir))
    return argos_dir


def record_installed_path(path: Path, app_data_dir: Path | None = None) -> None:
    """Record an app-created path in installed_manifest.json."""
    root = app_data_dir or get_app_data_dir()
    root.mkdir(parents=True, exist_ok=True)
    manifest_path = root / "installed_manifest.json"
    entries: list[str] = []
    if manifest_path.exists():
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                entries = [str(x) for x in data]
        except Exception:
            entries = []
    resolved = str(path.resolve())
    if resolved not in entries:
        entries.append(resolved)
        manifest_path.write_text(json.dumps(entries, indent=2), encoding="utf-8")


def _compute_size(path: Path) -> int:
    """Return total byte size of a file or directory tree."""
    if not path.exists():
        return 0
    if path.is_file():
        try:
            return path.stat().st_size
        except OSError:
            return 0
    total = 0
    for item in path.rglob("*"):
        if item.is_file():
            try:
                total += item.stat().st_size
            except OSError:
                pass
    return total


def format_bytes(size_bytes: int) -> str:
    """Format byte counts into human-readable units."""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024**2:
        return f"{size_bytes / 1024:.1f} KB"
    if size_bytes < 1024**3:
        return f"{size_bytes / (1024**2):.1f} MB"
    return f"{size_bytes / (1024**3):.2f} GB"


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def is_safe_app_owned_path(
    target: Path,
    app_data_dir: Path | None = None,
    project_root: Path | None = None,
    frozen_dir: Path | None = None,
    user_dirs: list[Path] | None = None,
) -> tuple[bool, str]:
    """Strictly validate that a path is app-owned and never touches system or user files."""
    resolved = target.resolve()
    raw_lower = str(resolved).lower()

    if resolved.suffix.lower() in _USER_MEDIA_SUFFIXES:
        return False, "Refused: user media or subtitle file."

    for marker in _FORBIDDEN_NAME_MARKERS:
        if marker in raw_lower:
            return False, f"Refused: protected system/third-party path ({marker})."

    # Never allow deleting AppData roots themselves.
    if resolved.name.lower() in {"appdata", "local", "roaming", "program files", "program files (x86)", "users"}:
        return False, "Refused: system root directory."

    # Never allow deleting configured user video or subtitle output folders.
    if user_dirs is None:
        try:
            settings = AppSettings.load()
            user_dirs = [
                Path(p)
                for p in (settings.video_source_dir, settings.srt_output_dir)
                if p
            ]
        except Exception:
            user_dirs = []
    for udir in user_dirs:
        try:
            ures = udir.resolve()
        except OSError:
            continue
        if resolved == ures or _is_within(resolved, ures) or _is_within(ures, resolved):
            return False, "Refused: overlaps user video or subtitle folder."

    app_dir = (app_data_dir or get_app_data_dir()).resolve()
    if _is_within(resolved, app_dir):
        return True, "App-owned SubtitleGenerator data."

    if frozen_dir is not None and _is_within(resolved, frozen_dir.resolve()):
        return True, "Frozen SubtitleGenerator runtime directory."

    if project_root is not None:
        venv_dir = (project_root / ".venv").resolve()
        if resolved == venv_dir or _is_within(resolved, venv_dir):
            return True, "Project-local .venv directory."

    return False, "Refused: path is outside SubtitleGenerator app-owned boundaries."


def inspect_uninstall_targets(
    app_data_dir: Path | None = None,
    project_root: Path | None = None,
    is_frozen: bool | None = None,
    executable_path: Path | None = None,
) -> UninstallPlan:
    """Compute exact app-owned paths and byte sizes for uninstall or cache cleanup."""
    root = (app_data_dir or get_app_data_dir()).resolve()
    frozen = bool(getattr(sys, "frozen", False)) if is_frozen is None else is_frozen
    exe_path = executable_path or Path(sys.executable)
    proj_root = project_root or Path(__file__).resolve().parents[3]

    targets: list[UninstallTarget] = []

    models_dir = root / "models"
    models_size = _compute_size(models_dir)
    targets.append(
        UninstallTarget(
            category="models",
            label="Downloaded AI Models & Language Packs",
            path=models_dir,
            size_bytes=models_size,
            exists=models_dir.exists(),
            optional=False,
            default_selected=True,
        )
    )

    for fname, label in (
        ("settings.json", "App Settings & History"),
        ("fonts", "Uploaded Custom Fonts"),
        ("installed_manifest.json", "App Install Manifest"),
    ):
        p = root / fname
        targets.append(
            UninstallTarget(
                category="app_data",
                label=label,
                path=p,
                size_bytes=_compute_size(p),
                exists=p.exists(),
                optional=False,
                default_selected=True,
            )
        )

    app_runtime_bytes = 0
    if frozen:
        bundle_dir = exe_path.resolve().parent
        app_runtime_bytes = _compute_size(bundle_dir)
        targets.append(
            UninstallTarget(
                category="runtime",
                label="Standalone Application Bundle",
                path=bundle_dir,
                size_bytes=app_runtime_bytes,
                exists=bundle_dir.exists(),
                optional=False,
                default_selected=True,
                is_frozen_runtime=True,
            )
        )
    else:
        src_pkg_dir = (proj_root / "src" / "subtitle_generator").resolve()
        app_runtime_bytes = _compute_size(src_pkg_dir)
        venv_dir = (proj_root / ".venv").resolve()
        targets.append(
            UninstallTarget(
                category="runtime",
                label="Project Virtual Environment (./.venv)",
                path=venv_dir,
                size_bytes=_compute_size(venv_dir),
                exists=venv_dir.exists(),
                optional=True,
                default_selected=False,
            )
        )

    total = sum(t.size_bytes for t in targets if t.exists and t.default_selected)
    return UninstallPlan(
        app_data_dir=root,
        targets=targets,
        total_bytes=total,
        models_bytes=models_size,
        app_runtime_bytes=app_runtime_bytes,
        is_frozen=frozen,
    )


def _schedule_post_exit_cleanup(bundle_dir: Path) -> bool:
    """Schedule detached removal of a frozen bundle directory after process exit."""
    if os.name != "nt":
        return False
    try:
        cmd = f'ping 127.0.0.1 -n 3 > nul & rmdir /s /q "{bundle_dir}"'
        subprocess.Popen(
            ["cmd", "/c", cmd],
            creationflags=getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NO_WINDOW", 0),
            close_fds=True,
        )
        return True
    except Exception:
        return False


def execute_uninstall(
    targets: list[UninstallTarget],
    app_data_dir: Path | None = None,
    project_root: Path | None = None,
    frozen_dir: Path | None = None,
    user_dirs: list[Path] | None = None,
) -> UninstallResult:
    """Safely remove validated app-owned targets, refusing any external path."""
    result = UninstallResult()
    app_dir = (app_data_dir or get_app_data_dir()).resolve()

    for target in targets:
        safe, reason = is_safe_app_owned_path(
            target.path,
            app_data_dir=app_dir,
            project_root=project_root,
            frozen_dir=frozen_dir,
            user_dirs=user_dirs,
        )
        if not safe:
            result.refused.append((target.path, reason))
            continue

        if not target.path.exists():
            continue

        if target.is_frozen_runtime:
            if _schedule_post_exit_cleanup(target.path):
                result.scheduled_post_exit_cleanup = True
                result.removed.append(target.path)
                result.freed_bytes += target.size_bytes
            else:
                result.errors.append((target.path, "Could not schedule post-exit cleanup."))
            continue

        try:
            if target.path.is_dir():
                shutil.rmtree(target.path)
            else:
                target.path.unlink()
            result.removed.append(target.path)
            result.freed_bytes += target.size_bytes
        except OSError as exc:
            result.errors.append((target.path, str(exc)))

    # Clean up empty SubtitleGenerator root dir if all app_data was removed.
    if app_dir.exists():
        try:
            if not any(app_dir.iterdir()):
                app_dir.rmdir()
        except OSError:
            pass

    return result


def clear_models_and_cache(app_data_dir: Path | None = None) -> UninstallResult:
    """Remove only downloaded AI models and language packs while keeping the app."""
    plan = inspect_uninstall_targets(app_data_dir=app_data_dir)
    model_targets = [t for t in plan.targets if t.category == "models"]
    return execute_uninstall(model_targets, app_data_dir=plan.app_data_dir)
