"""Read-only local system and hardware inspection helpers."""
import platform
import shutil
import subprocess
from datetime import datetime


class SystemTools:

    @staticmethod
    def get_time():
        return datetime.now().strftime("%I:%M:%S %p")

    @staticmethod
    def get_gpu_info():
        """Query NVIDIA GPUs through nvidia-smi without making it a dependency."""
        executable = shutil.which("nvidia-smi")
        if not executable:
            return {
                "available": False,
                "vendor": "NVIDIA",
                "status": "nvidia-smi not found",
                "devices": [],
            }

        query = (
            "name,memory.total,memory.used,temperature.gpu,utilization.gpu"
        )
        try:
            completed = subprocess.run(
                [
                    executable,
                    f"--query-gpu={query}",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
                timeout=4,
                check=False,
                shell=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            return {
                "available": False,
                "vendor": "NVIDIA",
                "status": f"GPU query failed: {error}",
                "devices": [],
            }

        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "nvidia-smi failed").strip()
            return {
                "available": False,
                "vendor": "NVIDIA",
                "status": detail[:300],
                "devices": [],
            }

        devices = []
        for line in completed.stdout.splitlines():
            values = [value.strip() for value in line.split(",", 4)]
            if len(values) != 5:
                continue
            name, total, used, temperature, utilization = values
            try:
                device = {
                    "name": name,
                    "memory_total_mib": int(total),
                    "memory_used_mib": int(used),
                    "temperature_c": int(temperature),
                    "utilization_percent": int(utilization),
                }
            except ValueError:
                # Keep the device visible even if a driver reports N/A for a metric.
                device = {
                    "name": name,
                    "memory_total_mib": _optional_int(total),
                    "memory_used_mib": _optional_int(used),
                    "temperature_c": _optional_int(temperature),
                    "utilization_percent": _optional_int(utilization),
                }
            devices.append(device)

        return {
            "available": bool(devices),
            "vendor": "NVIDIA",
            "status": "detected" if devices else "No NVIDIA GPU reported by nvidia-smi",
            "devices": devices,
        }

    @staticmethod
    def get_system_info():
        return {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "gpu": SystemTools.get_gpu_info(),
        }


def _optional_int(value: str):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
