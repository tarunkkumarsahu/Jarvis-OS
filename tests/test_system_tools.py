import subprocess
import unittest
from unittest.mock import patch, Mock

from tools.system_tools import SystemTools


class SystemToolsTests(unittest.TestCase):
    @patch("tools.system_tools.shutil.which", return_value=None)
    def test_gpu_info_reports_nvidia_smi_missing(self, which):
        result = SystemTools.get_gpu_info()
        self.assertFalse(result["available"])
        self.assertEqual(result["vendor"], "NVIDIA")
        self.assertEqual(result["devices"], [])

    @patch("tools.system_tools.subprocess.run")
    @patch("tools.system_tools.shutil.which", return_value=r"C:\Windows\System32\nvidia-smi.exe")
    def test_gpu_info_parses_nvidia_device(self, which, run):
        run.return_value = Mock(
            returncode=0,
            stdout="NVIDIA GeForce RTX 5060 Laptop GPU, 8192, 1024, 38, 12\n",
            stderr="",
        )
        result = SystemTools.get_gpu_info()
        self.assertTrue(result["available"])
        self.assertEqual(result["devices"][0]["name"], "NVIDIA GeForce RTX 5060 Laptop GPU")
        self.assertEqual(result["devices"][0]["memory_total_mib"], 8192)
        self.assertEqual(result["devices"][0]["memory_used_mib"], 1024)
        self.assertEqual(result["devices"][0]["temperature_c"], 38)
        self.assertEqual(result["devices"][0]["utilization_percent"], 12)
        self.assertFalse(run.call_args.kwargs["shell"])

    @patch("tools.system_tools.subprocess.run")
    @patch("tools.system_tools.shutil.which", return_value="/usr/bin/nvidia-smi")
    def test_gpu_info_keeps_device_when_driver_metric_is_na(self, which, run):
        run.return_value = Mock(
            returncode=0,
            stdout="NVIDIA Test GPU, 8192, N/A, 42, N/A\n",
            stderr="",
        )
        result = SystemTools.get_gpu_info()
        device = result["devices"][0]
        self.assertEqual(device["name"], "NVIDIA Test GPU")
        self.assertIsNone(device["memory_used_mib"])
        self.assertEqual(device["temperature_c"], 42)
        self.assertIsNone(device["utilization_percent"])

    @patch("tools.system_tools.subprocess.run", side_effect=subprocess.TimeoutExpired("nvidia-smi", 4))
    @patch("tools.system_tools.shutil.which", return_value="/usr/bin/nvidia-smi")
    def test_gpu_info_handles_timeout(self, which, run):
        result = SystemTools.get_gpu_info()
        self.assertFalse(result["available"])
        self.assertIn("GPU query failed", result["status"])

    @patch("tools.system_tools.subprocess.run")
    @patch("tools.system_tools.shutil.which", return_value="/usr/bin/nvidia-smi")
    def test_gpu_info_reports_driver_error(self, which, run):
        run.return_value = Mock(returncode=1, stdout="", stderr="driver not ready")
        result = SystemTools.get_gpu_info()
        self.assertFalse(result["available"])
        self.assertIn("driver not ready", result["status"])

    @patch("tools.system_tools.platform.processor", return_value="Intel CPU")
    @patch("tools.system_tools.platform.machine", return_value="AMD64")
    @patch("tools.system_tools.platform.release", return_value="11")
    @patch("tools.system_tools.platform.system", return_value="Windows")
    @patch.object(SystemTools, "get_gpu_info", return_value={
        "available": True,
        "vendor": "NVIDIA",
        "status": "detected",
        "devices": [{"name": "NVIDIA GeForce RTX 5060 Laptop GPU"}],
    })
    def test_system_info_contains_cpu_and_gpu(self, gpu, system, release, machine, processor):
        result = SystemTools.get_system_info()
        self.assertEqual(result["processor"], "Intel CPU")
        self.assertEqual(result["gpu"]["devices"][0]["name"], "NVIDIA GeForce RTX 5060 Laptop GPU")


if __name__ == "__main__":
    unittest.main()
