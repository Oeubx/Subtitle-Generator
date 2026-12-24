"""Strictly offline multi-language subtitle translation powered by Argos Translate (CTranslate2)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from subtitle_generator.core.srt_model import (
    SubtitleDocument,
    build_output_subtitle_path,
    save_subtitle,
)


class TranslationCancelledError(Exception):
    """Raised when the user cancels an active offline translation job."""


@dataclass(frozen=True)
class OfflineLanguage:
    """Installed offline language metadata from Argos Translate."""

    code: str
    name: str


@dataclass(frozen=True)
class LanguagePair:
    """Represents a downloadable or installed Argos language pair."""

    from_code: str
    from_name: str
    to_code: str
    to_name: str
    installed: bool = False


class OfflineTranslationService:
    """100% offline multi-language subtitle translation preserving timings and ASS styles."""

    def __init__(self, translate_fn: Callable[[str, str, str], str] | None = None) -> None:
        # Optional injectable translate_fn(text, from_code, to_code) for deterministic unit tests
        self._translate_fn = translate_fn

    def list_installed_languages(self) -> list[OfflineLanguage]:
        """List languages available offline with zero network calls."""
        try:
            import argostranslate.translate as argos_translate

            langs = argos_translate.get_installed_languages()
            return [OfflineLanguage(code=lang.code, name=lang.name) for lang in langs]
        except Exception:
            return []

    def get_available_targets(self, from_code: str) -> list[OfflineLanguage]:
        """Return installed offline languages reachable from from_code (direct or pivot via English)."""
        try:
            import argostranslate.translate as argos_translate

            langs = argos_translate.get_installed_languages()
            src = next((l for l in langs if l.code == from_code), None)
            if src is None:
                return []
            targets: list[OfflineLanguage] = []
            for dst in langs:
                if dst.code == from_code:
                    continue
                if src.get_translation(dst) is not None:
                    targets.append(OfflineLanguage(code=dst.code, name=dst.name))
            return targets
        except Exception:
            return []

    def install_package_from_file(self, argosmodel_path: Path | str) -> None:
        """Install an offline .argosmodel language pack directly from local disk/USB (zero internet)."""
        p = Path(argosmodel_path)
        if not p.exists():
            raise FileNotFoundError(f"Language pack not found: {p}")
        if p.suffix.lower() != ".argosmodel":
            raise ValueError(f"Expected an .argosmodel file, got {p.name}")

        import argostranslate.package as argos_package

        argos_package.install_from_path(p)

    def list_installed_packages(self) -> list[tuple[str, str, str]]:
        """Return installed Argos (from_code, to_code, display_label) tuples."""
        try:
            import argostranslate.package as argos_package

            pkgs = argos_package.get_installed_packages()
            return [
                (
                    str(pkg.from_code),
                    str(pkg.to_code),
                    f"{pkg.from_name} ({pkg.from_code}) → {pkg.to_name} ({pkg.to_code})",
                )
                for pkg in pkgs
            ]
        except Exception:
            return []

    def uninstall_package(self, from_code: str, to_code: str) -> bool:
        """Uninstall an Argos language pack by language pair codes."""
        try:
            import argostranslate.package as argos_package

            for pkg in argos_package.get_installed_packages():
                if pkg.from_code == from_code and pkg.to_code == to_code:
                    argos_package.uninstall(pkg)
                    return True
            return False
        except Exception:
            return False

    def list_downloadable_packages(self) -> list[LanguagePair]:
        """Fetch the online Argos package index (only called when user explicitly opens Download)."""
        import argostranslate.package as argos_package

        argos_package.update_package_index()
        installed = {
            (pkg.from_code, pkg.to_code)
            for pkg in argos_package.get_installed_packages()
        }
        available = argos_package.get_available_packages()
        return [
            LanguagePair(
                from_code=pkg.from_code,
                from_name=pkg.from_name,
                to_code=pkg.to_code,
                to_name=pkg.to_name,
                installed=(pkg.from_code, pkg.to_code) in installed,
            )
            for pkg in available
        ]

    def download_and_install_package(self, from_code: str, to_code: str) -> None:
        """One-time download of an Argos language pack so it can be used offline permanently."""
        import argostranslate.package as argos_package

        argos_package.update_package_index()
        available = argos_package.get_available_packages()
        match = next(
            (pkg for pkg in available if pkg.from_code == from_code and pkg.to_code == to_code),
            None,
        )
        if match is None:
            raise ValueError(f"No Argos language pack found for {from_code} -> {to_code}.")
        downloaded = match.download()
        argos_package.install_from_path(downloaded)

    def _translate_text(self, text: str, from_code: str, to_code: str) -> str:
        if not text.strip():
            return text
        if self._translate_fn is not None:
            return self._translate_fn(text, from_code, to_code)

        import argostranslate.translate as argos_translate

        langs = argos_translate.get_installed_languages()
        src = next((l for l in langs if l.code == from_code), None)
        dst = next((l for l in langs if l.code == to_code), None)
        if src is None or dst is None:
            raise RuntimeError(
                f"Offline language pack for '{from_code}' -> '{to_code}' is not installed. "
                "Open Offline Packs to install or import an .argosmodel file."
            )
        translation = src.get_translation(dst)
        if translation is None:
            raise RuntimeError(
                f"No offline translation path available from '{from_code}' to '{to_code}'."
            )
        return str(translation.translate(text))

    def translate_document(
        self,
        doc: SubtitleDocument,
        from_code: str,
        to_code: str,
        *,
        target_language_name: str | None = None,
        progress_cb: Callable[[float, str], None] | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> SubtitleDocument:
        """Translate all cues offline while strictly preserving timings, indices, line breaks, and ASS styles."""
        translated = doc.clone()
        translated.language = target_language_name or to_code.upper()
        total = len(translated.cues)

        for i, cue in enumerate(translated.cues):
            if cancel_check and cancel_check():
                raise TranslationCancelledError("Translation cancelled by user.")

            # Preserve explicit multi-line breaks cue-by-cue
            lines = cue.text.split("\n")
            new_lines = [
                self._translate_text(line, from_code, to_code) if line.strip() else ""
                for line in lines
            ]
            cue.text = "\n".join(new_lines)

            if progress_cb and total > 0:
                progress_cb(
                    (i + 1) / total,
                    f"Translating to {translated.language}... ({i + 1}/{total})",
                )

        return translated

    def export_documents(
        self,
        base_doc: SubtitleDocument,
        *,
        output_dir: Path | str,
        video_path: Path | str,
        source_code: str,
        target_languages: list[tuple[str, str]],  # [(code, display_name), ...]
        save_mode: str = "single",  # "single" (default) | "multiple"
        also_export_srt: bool = False,
        progress_cb: Callable[[float, str], None] | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> list[tuple[SubtitleDocument, Path]]:
        """Save one file (default) or multiple language files (<video-name>-<lang>.srt/.ass)."""
        results: list[tuple[SubtitleDocument, Path]] = []

        if save_mode == "single" or not target_languages:
            # If user picked a single target language different from base, translate & save that 1 file
            if len(target_languages) == 1 and target_languages[0][0] != source_code:
                code, label = target_languages[0]
                t_doc = self.translate_document(
                    base_doc,
                    source_code,
                    code,
                    target_language_name=label,
                    progress_cb=progress_cb,
                    cancel_check=cancel_check,
                )
                out_path = build_output_subtitle_path(output_dir, video_path, label, base_doc.mode)
                save_subtitle(t_doc, out_path, also_export_srt=also_export_srt)
                results.append((t_doc, out_path))
                return results

            out_path = build_output_subtitle_path(
                output_dir, video_path, base_doc.language, base_doc.mode
            )
            save_subtitle(base_doc, out_path, also_export_srt=also_export_srt)
            results.append((base_doc, out_path))
            return results

        # Multiple file-languages mode: save base doc first, then each requested target language
        base_path = build_output_subtitle_path(
            output_dir, video_path, base_doc.language, base_doc.mode
        )
        save_subtitle(base_doc, base_path, also_export_srt=also_export_srt)
        results.append((base_doc, base_path))

        for idx, (code, label) in enumerate(target_languages):
            if code == source_code:
                continue
            t_doc = self.translate_document(
                base_doc,
                source_code,
                code,
                target_language_name=label,
                progress_cb=progress_cb,
                cancel_check=cancel_check,
            )
            out_path = build_output_subtitle_path(output_dir, video_path, label, base_doc.mode)
            save_subtitle(t_doc, out_path, also_export_srt=also_export_srt)
            results.append((t_doc, out_path))

        return results
