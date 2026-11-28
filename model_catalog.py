"""Pinned Parakeet v3 + OPUS-MT models and local device settings."""
import json
import os
import platform
from pathlib import Path
from runtime_config import ROOT, runtime_dir, models_dir

MANIFEST = json.loads((ROOT / 'models.json').read_text(encoding='utf-8'))
SPEECH_MODELS = {'parakeet-v3': {'label': 'Parakeet v3', 'size': 'CPU 671 MB · NVIDIA 2,55 GB · Apple 2,51 GB', 'note': 'Sesi yazıya döker; bu uygulama İngilizce → Türkçe içindir.'}}
DEFAULT_SETTINGS = {'device': 'auto', 'speech_model': 'parakeet-v3', 'translation_model': 'opus-mt'}
PROFILES = {'onnx-int8': 'cpu', 'onnx': 'cuda', 'mlx': 'mlx'}


def validate_settings(value):
    if not isinstance(value, dict) or set(value) - set(DEFAULT_SETTINGS):
        raise ValueError('Ayarlar geçersiz.')
    result = {**DEFAULT_SETTINGS, **value}
    if result['device'] not in ('auto', 'cpu', 'gpu'):
        raise ValueError('Cihaz tercihi geçersiz.')
    if result['speech_model'] not in ('parakeet-v3', 'auto') or result['translation_model'] != 'opus-mt':
        raise ValueError('Bu sürüm Parakeet v3 + OPUS-MT kullanır.')
    return result


def load_settings():
    try:
        return validate_settings(json.loads((runtime_dir() / 'settings.json').read_text(encoding='utf-8')))
    except (OSError, ValueError, TypeError):
        return dict(DEFAULT_SETTINGS)


def save_settings(value):
    import uuid
    value = validate_settings(value)
    runtime_dir().mkdir(parents=True, exist_ok=True)
    temp = runtime_dir() / ('.settings-' + uuid.uuid4().hex)
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(str(temp), str(runtime_dir() / 'settings.json'))
    return value


def acceleration_config():
    try:
        return json.loads((ROOT / '.accelerated-runtime.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def mlx_available():
    python = acceleration_config().get('python', '')
    return platform.system() == 'Darwin' and platform.machine().lower() in ('arm64', 'aarch64') and bool(python) and Path(python).is_file()


def profile_path(profile):
    return models_dir() / MANIFEST[profile]['directory']


def profile_ready(profile):
    path, spec = profile_path(profile), MANIFEST[profile]
    try:
        marker = json.loads((path / '.complete.json').read_text(encoding='utf-8'))
        return marker['revision'] == spec['revision'] and all((path / name).stat().st_size == info['bytes'] for name,info in spec['files'].items())
    except (OSError, ValueError, KeyError):
        return False


def model_path(model_id, backend='onnx-int8'):
    return profile_path(PROFILES[backend])


def speech_ready(model_id='parakeet-v3', backend='onnx-int8'):
    return model_id == 'parakeet-v3' and profile_ready(PROFILES[backend])


def translation_path(model_id='opus-mt'):
    return profile_path('translation')


def execution_plan(settings, hardware):
    settings = validate_settings(settings)
    pref = settings['device']
    if pref != 'cpu' and hardware.get('mlx') and profile_ready('mlx'):
        backend, device, compute = 'mlx', 'mlx', 'bfloat16'
    elif pref != 'cpu' and hardware.get('cuda_speech') and profile_ready('cuda'):
        backend, device, compute = 'onnx', 'cuda', 'float32'
    elif pref == 'gpu':
        raise ValueError('GPU motoru/modeli hazır değil. NVIDIA: python bootstrap.py --accelerator cuda. Apple Silicon: --accelerator auto. CPU da seçebilirsiniz.')
    elif profile_ready('cpu'):
        backend, device, compute = 'onnx-int8', 'cpu', 'int8'
    else:
        raise ValueError('Parakeet modeli eksik. Baslat dosyasını açarak kurulumu tamamlayın.')
    if not profile_ready('translation'):
        raise ValueError('OPUS-MT modeli eksik. Baslat dosyasını açarak kurulumu tamamlayın.')
    return {'speech_model': 'parakeet-v3', 'speech_backend': backend, 'speech': device, 'compute': compute, 'translation_model': 'opus-mt', 'translation': 'cuda' if pref != 'cpu' and hardware.get('cuda_translation') else 'cpu', 'note': hardware.get('note', '')}


def settings_info(hardware):
    settings = load_settings()
    try:
        plan, error = execution_plan(settings, hardware), ''
    except ValueError as exc:
        plan, error = None, str(exc)
    cpu = profile_ready('cpu')
    gpu = profile_ready('mlx') and hardware.get('mlx') or profile_ready('cuda') and hardware.get('cuda_speech')
    return {'settings': settings, 'hardware': hardware, 'models': [{'id':'parakeet-v3', **SPEECH_MODELS['parakeet-v3'], 'installed': bool(cpu or gpu), 'cpuInstalled':cpu, 'mlxInstalled':bool(gpu), 'available':True}], 'recommended':'parakeet-v3', 'effective':plan, 'error':error, 'modelDirectory':str(models_dir())}
