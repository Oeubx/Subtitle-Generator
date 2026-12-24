"""Custom .ttf/.otf font upload, local library storage, and Qt registration."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from subtitle_generator.core.settings import get_app_data_dir

SUPPORTED_FONT_EXTENSIONS = {".ttf", ".otf"}


@dataclass(frozen=True)
class ImportedFont:
    """Represents a user-uploaded font stored in the local app library."""

    family: str
    path: Path


class FontManager:
    """Manages user-uploaded .ttf/.otf fonts for Video Editing mode."""

    def __init__(self, fonts_dir: Path | None = None) -> None:
        self.fonts_dir = fonts_dir or (get_app_data_dir() / "fonts")
        self._registered: dict[Path, str] = {}

    def import_font(self, source_path: Path | str) -> ImportedFont:
        """Copy a .ttf/.otf font into the local library and register it with Qt if active."""
        src = Path(source_path)
        if not src.exists():
            raise FileNotFoundError(f"Font file not found: {src}")
        if src.suffix.lower() not in SUPPORTED_FONT_EXTENSIONS:
            raise ValueError(
                f"Unsupported font format '{src.suffix}'. Use .ttf or .otf files."
            )

        self.fonts_dir.mkdir(parents=True, exist_ok=True)
        dest = self.fonts_dir / src.name
        if src.resolve() != dest.resolve():
            shutil.copy2(src, dest)

        family = self.register_font(dest)
        return ImportedFont(family=family, path=dest)

    def register_font(self, font_path: Path | str) -> str:
        """Register a local font file with Qt QFontDatabase when a Qt app is available."""
        p = Path(font_path)
        if p in self._registered:
            return self._registered[p]

        family = p.stem
        try:
            from PySide6.QtGui import QFontDatabase
            from PySide6.QtWidgets import QApplication

            if QApplication.instance() is not None:
                font_id = QFontDatabase.addApplicationFont(str(p))
                if font_id != -1:
                    families = QFontDatabase.applicationFontFamilies(font_id)
                    if families:
                        family = families[0]
        except Exception:
            pass

        self._registered[p] = family
        return family

    def load_all_local_fonts(self) -> list[ImportedFont]:
        """Discover and register all .ttf/.otf files stored in fonts_dir."""
        if not self.fonts_dir.exists():
            return []
        results: list[ImportedFont] = []
        for candidate in sorted(self.fonts_dir.iterdir()):
            if candidate.is_file() and candidate.suffix.lower() in SUPPORTED_FONT_EXTENSIONS:
                family = self.register_font(candidate)
                results.append(ImportedFont(family=family, path=candidate))
        return results

    def copy_font_alongside(self, font_path: Path | str, output_subtitle_path: Path | str) -> Path | None:
        """Copy a custom font file into a sibling 'fonts/' directory next to an exported .ass file."""
        src = Path(font_path)
        if not src.exists() or src.suffix.lower() not in SUPPORTED_FONT_EXTENSIONS:
            return None
        dest_dir = Path(output_subtitle_path).parent / "fonts"
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / src.name
        if src.resolve() != dest.resolve():
            shutil.copy2(src, dest)
        return dest
