"""Probe accelerators in a separate process so missing GPU DLLs cannot crash HTTP."""
import ctypes
import importlib.util
import json
import os
import platform
import shutil
import site
import subprocess
import sys
import threading
import time
import runtime_config  # UTF-8 for standalone probes and their parent process.
from pathlib import Path

_DLL_HANDLES = []
_CACHE = None
_CACHE_TIME = 0.0
_LOCK = threading.Lock()


def configure_gpu_libraries():
    locations = []
    for base in site.getsitepackages():
        root = Path(base)
        locations.append(root / "torch" / "lib")
        if (root / "nvidia").is_dir():
            locations.extend(p for p in (root / "nvidia").glob("*/*") if p.name in ("bin", "lib") and p.is_dir())
    locations = [str(p) for p in locations if p.is_dir()]
    if locations:
        os.environ["PATH"] = os.pathsep.join(locations + [os.environ.get("PATH", "")])
    if os.name == "nt" and hasattr(os, "add_dll_directory"):
        for path in locations:
            try:
                _DLL_HANDLES.append(os.add_dll_directory(path))
            except OSError:
                pass
    return locations


def memory_gb():
    try:
        if os.name == "nt":
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(name, ctypes.c_ulonglong) for name in ("total", "available", "page_total", "page_available", "virtual_total", "virtual_available", "extended")]
            status = MEMORYSTATUSEX(); status.length = ctypes.sizeof(status)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
            return round(status.total / 1024 ** 3, 1)
        return round(os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 1024 ** 3, 1)
    except (OSError, ValueError, AttributeError):
        return 0


def nvidia_cards():
    command = shutil.which("nvidia-smi")
    if not command and os.name == "nt":
        candidate = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "NVIDIA Corporation/NVSMI/nvidia-smi.exe"
        if candidate.is_file(): command = str(candidate)
    if not command: return []
    try:
        out = subprocess.run([command, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=8)
        result = []
        if out.returncode == 0:
            for line in out.stdout.splitlines():
                name, memory = line.rsplit(",", 1)
                result.append({"name": name.strip(), "vram_gb": round(float(memory) / 1024, 1)})
        return result
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []


def probe():
    configure_gpu_libraries()
    cards = nvidia_cards()
    result = {"os": platform.system(), "cpu": platform.processor() or platform.machine(), "ram_gb": memory_gb(), "gpus": cards, "vram_gb": cards[0]["vram_gb"] if cards else 0, "cuda_speech": False, "cuda_translation": False, "compute_types": [], "mlx": False, "note": ""}
    try:
        import onnxruntime
        if "CUDAExecutionProvider" in onnxruntime.get_available_providers():
            if os.name == "nt":
                # Confirm the two required runtime DLLs are resolvable, not just the driver.
                ctypes.WinDLL("cublas64_12.dll")
                ctypes.WinDLL("cudnn64_9.dll")
            result.update(cuda_speech=True, compute_types=["float32"])
    except Exception:
        pass
    try:
        import torch
        if torch.cuda.is_available():
            # A real tiny allocation catches driver / wheel mismatch.
            torch.zeros(1, device="cuda")
            result["cuda_translation"] = True
            if not cards:
                properties = torch.cuda.get_device_properties(0)
                result["gpus"] = [{"name": properties.name, "vram_gb": round(properties.total_memory / 1024 ** 3, 1)}]
                result["vram_gb"] = result["gpus"][0]["vram_gb"]
    except Exception:
        pass
    result["cuda_speech"] = result["cuda_speech"] and result["cuda_translation"]
    if cards and not result["cuda_speech"]:
        result["note"] = "NVIDIA kartı bulundu; CUDA motoru hazır değil. GPU-Kurulum.bat ile kurulabilir. Otomatik mod CPU kullanır."
    elif not result["cuda_speech"]:
        result["note"] = "CPU motoru kullanılabilir. Windows'ta AMD/Intel kartlar bu sürümde CPU kullanır."
    return result


def get_hardware(refresh=False):
    global _CACHE, _CACHE_TIME
    with _LOCK:
        if not refresh and _CACHE is not None and time.monotonic() - _CACHE_TIME < 300:
            return dict(_CACHE)
        try:
            process = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--probe"], capture_output=True, text=True, encoding="utf-8", timeout=35)
            result = json.loads(process.stdout.strip().splitlines()[-1])
        except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
            result = {"os": platform.system(), "cpu": platform.machine(), "ram_gb": memory_gb(), "cuda_speech": False, "cuda_translation": False, "gpus": [], "vram_gb": 0, "compute_types": [], "note": "GPU kontrolü tamamlanamadı; otomatik mod CPU kullanır."}
        from model_catalog import mlx_available
        result["mlx"] = mlx_available()
        result["apple_silicon"] = platform.system() == "Darwin" and platform.machine().lower() in ("arm64", "aarch64")
        if result["mlx"] and not result["cuda_speech"]:
            result["note"] = "Apple Silicon / MLX hazır. Uyumlu konuşma ve çeviri modelleri GPU'da çalışabilir."
        _CACHE, _CACHE_TIME = result, time.monotonic()
        return dict(result)


if __name__ == "__main__":
    print(json.dumps(probe(), ensure_ascii=False))
