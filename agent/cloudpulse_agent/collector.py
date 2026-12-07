import platform
import socket
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psutil


def _read_windows_machine_guid() -> str | None:
    if not sys.platform.startswith("win"):
        return None
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Cryptography",
        ) as key:
            value, _ = winreg.QueryValueEx(key, "MachineGuid")
            cleaned = str(value).strip()
            return cleaned or None
    except OSError:
        return None


def _read_linux_machine_id() -> str | None:
    for candidate in (Path("/etc/machine-id"), Path("/var/lib/dbus/machine-id")):
        try:
            if candidate.is_file():
                cleaned = candidate.read_text(encoding="utf-8").strip()
                if cleaned:
                    return cleaned
        except OSError:
            continue
    return None


def resolve_machine_identifier(fallback_file: Path) -> str:
    """Resolve a stable host machine_identifier on Windows or Linux."""
    os_guid = _read_windows_machine_guid() or _read_linux_machine_id()
    if os_guid:
        return os_guid[:128]

    try:
        if fallback_file.is_file():
            existing = fallback_file.read_text(encoding="utf-8").strip()
            if existing:
                return existing[:128]
    except OSError:
        pass

    generated = str(uuid.uuid4())
    try:
        fallback_file.write_text(generated, encoding="utf-8")
    except OSError:
        pass
    return generated


class SystemMetricsCollector:
    """Collects real host telemetry using psutil and standard OS APIs."""

    def __init__(
        self,
        disk_path: str,
        machine_id: uuid.UUID | None = None,
        machine_id_file: Path = Path(".cloudpulse_machine_id"),
        cpu_sample_interval: float = 1.0,
    ) -> None:
        self._disk_path = disk_path
        self._machine_id = machine_id
        self._machine_identifier = resolve_machine_identifier(machine_id_file)
        self._cpu_sample_interval = cpu_sample_interval

    def warm_up(self) -> None:
        """Prime psutil's internal CPU counters before the first scheduled collection."""
        psutil.cpu_percent(interval=None)

    def collect(self) -> dict[str, Any]:
        """Collect a single telemetry payload matching POST /api/v1/metrics/ingest."""
        cpu_percent = round(float(psutil.cpu_percent(interval=self._cpu_sample_interval)), 2)
        cpu_percent = max(0.0, min(100.0, cpu_percent))

        vm = psutil.virtual_memory()
        disk = psutil.disk_usage(self._disk_path)
        net = psutil.net_io_counters()

        payload: dict[str, Any] = {
            "machine_identifier": self._machine_identifier,
            "hostname": socket.gethostname()[:255],
            "os_name": (platform.system() or "Unknown")[:64],
            "os_version": (platform.release() or "Unknown")[:128],
            "architecture": (platform.machine() or "Unknown")[:32],
            "recorded_at": datetime.now(UTC).isoformat(),
            "cpu_percent": cpu_percent,
            "ram_percent": max(0.0, min(100.0, round(float(vm.percent), 2))),
            "ram_total_bytes": int(vm.total),
            "ram_used_bytes": min(int(vm.used), int(vm.total)),
            "ram_available_bytes": min(int(vm.available), int(vm.total)),
            "disk_percent": max(0.0, min(100.0, round(float(disk.percent), 2))),
            "disk_total_bytes": int(disk.total),
            "disk_used_bytes": min(int(disk.used), int(disk.total)),
            "disk_available_bytes": min(int(disk.free), int(disk.total)),
            "network_bytes_sent": int(net.bytes_sent) if net is not None else 0,
            "network_bytes_recv": int(net.bytes_recv) if net is not None else 0,
        }

        if self._machine_id is not None:
            payload["machine_id"] = str(self._machine_id)

        return payload
