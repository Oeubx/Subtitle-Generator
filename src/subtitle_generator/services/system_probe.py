"""Zero-dependency system RAM, disk, and GPU VRAM probes for safe model validation."""

from __future__ import annotations

import ctypes
from dataclasses import dataclass
from pathlib import Path
import re
import shutil
import subprocess
import sys


@dataclass(frozen=True)
class SystemInfo:
    """Snapshot of host RAM, free disk space, and NVIDIA GPU VRAM (in MiB)."""

    total_ram_mb: int | None = None
    free_ram_mb: int | None = None
    free_disk_mb: int | None = None
    gpu_name: str | None = None
    vram_total_mb: int | None = None
    vram_free_mb: int | None = None


def _probe_ram_windows() -> tuple[int | None, int | None]:
    class _MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    stat = _MEMORYSTATUSEX()
    stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
        return None, None
    mb = 1024 * 1024
    return int(stat.ullTotalPhys // mb), int(stat.ullAvailPhys // mb)


def _probe_ram_linux() -> tuple[int | None, int | None]:
    meminfo = Path("/proc/meminfo").read_text(encoding="utf-8", errors="ignore")
    total_kb: int | None = None
    avail_kb: int | None = None
    for line in meminfo.splitlines():
        if line.startswith("MemTotal:"):
            total_kb = int(line.split()[1])
        elif line.startswith("MemAvailable:"):
            avail_kb = int(line.split()[1])
    return (
        (total_kb // 1024) if total_kb is not None else None,
        (avail_kb // 1024) if avail_kb is not None else None,
    )


def _probe_ram_macos() -> tuple[int | None, int | None]:
    total_out = subprocess.check_output(["sysctl", "-n", "hw.memsize"], timeout=2, text=True)
    total_mb = int(total_out.strip()) // (1024 * 1024)
    vm_out = subprocess.check_output(["vm_stat"], timeout=2, text=True)
    page_size = 4096
    m_ps = re.search(r"page size of (\d+) bytes", vm_out)
    if m_ps:
        page_size = int(m_ps.group(1))
    free_pages = 0
    for key in ("Pages free", "Pages inactive", "Pages speculative"):
        m_pg = re.search(rf"{key}:\s+(\d+)\.", vm_out)
        if m_pg:
            free_pages += int(m_pg.group(1))
    free_mb = (free_pages * page_size) // (1024 * 1024)
    return total_mb, free_mb


def probe_ram_mb() -> tuple[int | None, int | None]:
    """Return (total_ram_mb, free_ram_mb), or (None, None) if unavailable."""
    try:
        if sys.platform == "win32":
            return _probe_ram_windows()
        if sys.platform.startswith("linux"):
            return _probe_ram_linux()
        if sys.platform == "darwin":
            return _probe_ram_macos()
    except Exception:
        pass
    return None, None


def probe_free_disk_mb(target_dir: Path | str | None = None) -> int | None:
    """Return free disk space in MiB for target_dir (or home directory fallback)."""
    try:
        path = Path(target_dir) if target_dir else Path.home()
        probe = path
        while not probe.exists() and probe.parent != probe:
            probe = probe.parent
        usage = shutil.disk_usage(probe)
        return int(usage.free // (1024 * 1024))
    except Exception:
        return None


def probe_nvidia_vram() -> tuple[str | None, int | None, int | None]:
    """Query nvidia-smi for primary GPU name, total VRAM MiB, and free VRAM MiB."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None, None, None
    try:
        kwargs: dict = {"timeout": 3, "text": True, "stderr": subprocess.DEVNULL}
        if sys.platform == "win32":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        out = subprocess.check_output(
            [
                exe,
                "--query-gpu=name,memory.total,memory.free",
                "--format=csv,noheader,nounits",
            ],
            **kwargs,
        )
        first_line = next((ln.strip() for ln in out.splitlines() if ln.strip()), "")
        if not first_line:
            return None, None, None
        parts = [p.strip() for p in first_line.split(",")]
        if len(parts) < 3:
            return None, None, None
        return parts[0], int(float(parts[1])), int(float(parts[2]))
    except Exception:
        return None, None, None


def probe_display_adapter_name() -> str | None:
    """Return the primary display adapter name (e.g. Intel Iris Xe / AMD Radeon) without external deps."""
    if sys.platform != "win32":
        return None
    try:
        class _DISPLAY_DEVICEW(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.c_ulong),
                ("DeviceName", ctypes.c_wchar * 32),
                ("DeviceString", ctypes.c_wchar * 128),
                ("StateFlags", ctypes.c_ulong),
                ("DeviceID", ctypes.c_wchar * 128),
                ("DeviceKey", ctypes.c_wchar * 128),
            ]

        enum_fn = ctypes.windll.user32.EnumDisplayDevicesW
        dev = _DISPLAY_DEVICEW()
        dev.cb = ctypes.sizeof(_DISPLAY_DEVICEW)
        idx = 0
        fallback: str | None = None
        while enum_fn(None, idx, ctypes.byref(dev), 0):
            idx += 1
            name = (dev.DeviceString or "").strip()
            low = name.lower()
            if not name or "microsoft basic" in low or "virtual" in low or "mirror" in low:
                continue
            # Prefer primary active display device (DISPLAY_DEVICE_PRIMARY_DEVICE = 0x4)
            if dev.StateFlags & 0x4:
                return name
            if fallback is None:
                fallback = name
        return fallback
    except Exception:
        return None


def probe_system(target_dir: Path | str | None = None) -> SystemInfo:
    """Safely collect RAM, free disk, and GPU/graphics adapter details without raising."""
    total_ram, free_ram = probe_ram_mb()
    free_disk = probe_free_disk_mb(target_dir)
    gpu_name, vram_total, vram_free = probe_nvidia_vram()
    if not gpu_name:
        gpu_name = probe_display_adapter_name()
    return SystemInfo(
        total_ram_mb=total_ram,
        free_ram_mb=free_ram,
        free_disk_mb=free_disk,
        gpu_name=gpu_name,
        vram_total_mb=vram_total,
        vram_free_mb=vram_free,
    )
