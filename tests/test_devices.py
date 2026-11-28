import json
import os
import tempfile
import unittest
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from unittest.mock import patch
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import hardware_info
import model_catalog
import runtime_config
from engine_runtime import Runtime, WorkerFailure
from local_engine import LocalModelError


class DeviceTests(unittest.TestCase):
    def test_windows_auto_and_explicit_devices_use_model_plan(self):
        settings = dict(model_catalog.DEFAULT_SETTINGS)
        ready = {"cuda_speech":True,"cuda_translation":True}
        with patch.object(model_catalog,"profile_ready",return_value=True):
            self.assertEqual(model_catalog.execution_plan(settings,ready)["speech"],"cuda")
            self.assertEqual(model_catalog.execution_plan(dict(settings,device="cpu"),ready)["speech_backend"],"onnx-int8")
            self.assertEqual(model_catalog.execution_plan(settings,{})["speech"],"cpu")
            with self.assertRaisesRegex(ValueError,"GPU"):
                model_catalog.execution_plan(dict(settings,device="gpu"),{})

    def test_cpu_selection_does_not_select_an_mlx_model(self):
        with patch.object(model_catalog,"profile_ready",return_value=True):
            plan = model_catalog.execution_plan(dict(model_catalog.DEFAULT_SETTINGS,device="cpu"),{"mlx":True})
        self.assertEqual((plan["speech_model"],plan["speech_backend"]),("parakeet-v3","onnx-int8"))

    def test_gpu_failure_retries_parakeet_on_cpu_once(self):
        runtime = Runtime()
        runtime.plan = {"speech": "cuda", "speech_backend": "onnx", "speech_model": "parakeet-v3", "compute": "float32"}
        runtime.settings = {"device": "auto"}
        seen = []
        def worker(kind, check, report):
            seen.append(dict(runtime.plan))
            if len(seen) == 1: raise WorkerFailure("RuntimeError")
            return SimpleNamespace(call=lambda *args: [{"text": "Hello"}])
        runtime.worker = worker
        with patch("engine_runtime.speech_ready", return_value=True):
            result = runtime.transcribe(Path("test.wav"), "balanced", lambda: None, lambda _: None)
        self.assertEqual(result, [{"text": "Hello"}])
        self.assertEqual([p["speech"] for p in seen], ["cuda", "cpu"])
        self.assertEqual(runtime.plan["speech_model"], "parakeet-v3")
        self.assertIn("CPU", runtime.warning)

    def test_explicit_gpu_failure_does_not_silently_change_device(self):
        runtime = Runtime()
        runtime.plan = {"speech": "cuda"}
        runtime.settings = {"device": "gpu"}
        runtime.worker = lambda *args: (_ for _ in ()).throw(WorkerFailure("OutOfMemoryError"))
        with self.assertRaisesRegex(LocalModelError, "CPU"):
            runtime.transcribe(Path("test.wav"), "balanced", lambda: None, lambda _: None)
        self.assertEqual(runtime.plan["speech"], "cuda")

    def test_automatic_mlx_failure_uses_installed_cpu_fallback(self):
        runtime = Runtime()
        runtime.plan = {"speech": "mlx", "speech_backend": "mlx", "speech_model": "parakeet-v3"}
        runtime.settings = {"device": "auto"}
        called = []
        def worker(*args):
            called.append(runtime.plan["speech_model"])
            if len(called) == 1: raise WorkerFailure("GPUError")
            return SimpleNamespace(call=lambda *args: [])
        runtime.worker = worker
        with patch("engine_runtime.speech_ready", return_value=True):
            runtime.transcribe(Path("test.wav"), "balanced", lambda: None, lambda _: None)
        self.assertEqual(called, ["parakeet-v3", "parakeet-v3"])
        self.assertEqual(runtime.plan["speech_backend"], "onnx-int8")

    def test_cancellation_propagates_without_cpu_retry(self):
        class Stop(Exception): pass
        runtime = Runtime()
        runtime.plan = {"speech": "cuda"}; runtime.settings = {"device": "auto"}
        runtime.worker = lambda *args: (_ for _ in ()).throw(Stop())
        with self.assertRaises(Stop):
            runtime.transcribe(Path("test.wav"), "balanced", lambda: None, lambda _: None)
        self.assertEqual(runtime.plan["speech"], "cuda")


class StorageTests(unittest.TestCase):
    def test_missing_external_disk_is_not_recreated_on_internal_storage(self):
        absent = PurePosixPath("/Volumes/Dilce-unmounted-test/Modeller")
        with patch.object(runtime_config, "models_dir", return_value=absent), patch.object(os.path, "ismount", return_value=False):
            with self.assertRaisesRegex(RuntimeError, "harici disk bağlı değil"):
                runtime_config.check_model_storage()
        self.assertFalse(Path(str(absent)).exists())

    def test_model_location_can_be_separate_from_private_python_environment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".model-storage.json").write_text(json.dumps({"path": str(root / "external/models")}))
            (root / ".local-runtime.json").write_text(json.dumps({"path": str(root / "internal/runtime")}))
            with patch.object(runtime_config, "ROOT", root), patch.dict(os.environ, {}, clear=True):
                self.assertEqual(runtime_config.models_dir(), root / "external/models")
                self.assertEqual(runtime_config.runtime_dir(), root / "internal/runtime")


if __name__ == "__main__":
    unittest.main()
