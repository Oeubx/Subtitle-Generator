"""Manager for inspecting, optionally downloading, and removing local Whisper CTranslate2 models."""

from __future__ import annotations

from pathlib import Path
import shutil
import threading
import time
from typing import Callable

from subtitle_generator.core.model_catalog import MODEL_CATALOG, ModelSpec, get_model_spec
from subtitle_generator.core.settings import get_app_data_dir
from subtitle_generator.services.hardware import HardwareProfile, detect_hardware
from subtitle_generator.services.model_validation import validate_model_for_device
from subtitle_generator.services.system_probe import SystemInfo, probe_system


class ModelDownloadCancelledError(Exception):
    """Raised when a user cancels an optional Whisper model download."""


def _folder_size_bytes(root: Path) -> int:
    if not root.exists():
        return 0
    total = 0
    for p in root.rglob("*"):
        try:
            if p.is_file():
                total += p.stat().st_size
        except OSError:
            continue
    return total


class ModelManager:
    """Manages Whisper model files inside SubtitleGenerator/models/whisper."""

    def __init__(
        self,
        cache_dir: Path | None = None,
        downloader_fn: Callable[..., str | Path] | None = None,
    ) -> None:
        self.cache_dir = cache_dir or (get_app_data_dir() / "models" / "whisper")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._downloader_fn = downloader_fn

    def _matching_dirs(self, spec: ModelSpec) -> list[Path]:
        if not self.cache_dir.exists():
            return []
        repo_slug = spec.source_repo.replace("/", "--").lower() if spec.source_repo else ""
        exact_suffix = f"--faster-whisper-{spec.name.lower()}"
        matches: list[Path] = []
        for entry in self.cache_dir.iterdir():
            if not entry.is_dir():
                continue
            low = entry.name.lower()
            if (
                low == spec.name.lower()
                or (repo_slug and repo_slug in low)
                or low.endswith(exact_suffix)
            ):
                matches.append(entry)
        return matches

    def is_installed(self, model_name: str) -> bool:
        """Return True when the model's CTranslate2 weights exist locally in cache_dir."""
        spec = get_model_spec(model_name)
        for folder in self._matching_dirs(spec):
            if any(folder.rglob("model.bin")) or any(folder.iterdir()):
                return True
        return False

    def installed_models(self) -> set[str]:
        return {name for name in MODEL_CATALOG if self.is_installed(name)}

    def installed_size_mb(self, model_name: str) -> float:
        spec = get_model_spec(model_name)
        total_bytes = sum(_folder_size_bytes(d) for d in self._matching_dirs(spec))
        return total_bytes / (1024.0 * 1024.0)

    def delete_model(self, model_name: str) -> bool:
        """Remove a downloaded model from SubtitleGenerator's local Whisper cache."""
        spec = get_model_spec(model_name)
        removed = False
        for folder in self._matching_dirs(spec):
            # Strict boundary check: only delete directories directly inside self.cache_dir
            if folder.resolve().parent == self.cache_dir.resolve():
                shutil.rmtree(folder, ignore_errors=True)
                removed = True
        return removed

    def download_model(
        self,
        model_name: str,
        *,
        system: SystemInfo | None = None,
        profile: HardwareProfile | None = None,
        progress_cb: Callable[[float, str], None] | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> Path:
        """Validate device/disk requirements and download an optional Whisper model."""
        if model_name not in MODEL_CATALOG:
            raise ValueError(f"Unknown Whisper model: {model_name}")
        spec = MODEL_CATALOG[model_name]
        hw = profile or detect_hardware()
        sys_info = system or probe_system(self.cache_dir)

        verdict = validate_model_for_device(spec, sys_info, hw, for_download=True)
        if verdict.is_blocked:
            raise ValueError(verdict.summary)

        self.cache_dir.mkdir(parents=True, exist_ok=True)
        before_bytes = _folder_size_bytes(self.cache_dir)
        expected_bytes = max(1, spec.download_mb * 1024 * 1024)

        result_holder: dict[str, object] = {}

        def _target() -> None:
            try:
                if self._downloader_fn is not None:
                    out = self._downloader_fn(spec.name, cache_dir=str(self.cache_dir))
                else:
                    from faster_whisper.utils import download_model as fw_download

                    out = fw_download(spec.name, cache_dir=str(self.cache_dir))
                result_holder["path"] = Path(out)
            except Exception as exc:
                result_holder["error"] = exc

        thread = threading.Thread(target=_target, daemon=True)
        thread.start()

        if progress_cb:
            progress_cb(0.01, f"Starting download for {spec.name} (~{spec.download_mb} MB)...")

        while thread.is_alive():
            if cancel_check and cancel_check():
                raise ModelDownloadCancelledError(f"Cancelled download of {spec.name}.")
            current_bytes = max(0, _folder_size_bytes(self.cache_dir) - before_bytes)
            frac = min(0.97, current_bytes / float(expected_bytes))
            if progress_cb:
                dl_mb = current_bytes / (1024.0 * 1024.0)
                progress_cb(frac, f"Downloading {spec.name}... ({dl_mb:.0f} / ~{spec.download_mb} MB)")
            time.sleep(0.2)

        thread.join()
        if "error" in result_holder:
            raise RuntimeError(str(result_holder["error"]))
        out_path = result_holder.get("path")
        if not isinstance(out_path, Path):
            raise RuntimeError(f"Download for {spec.name} did not return a valid path.")

        if progress_cb:
            progress_cb(1.0, f"Installed {spec.name}.")
        return out_path
