#!/usr/bin/env python3
"""Create private runtimes, download Parakeet + OPUS-MT, launch loopback UI."""
import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from runtime_config import ROOT, runtime_dir, check_model_storage


def run(args, env=None):
    subprocess.run([str(a) for a in args], check=True, cwd=str(ROOT), env=env)


def compatible_python():
    candidates = [[sys.executable]]
    if os.name == 'nt' and shutil.which('py'):
        candidates += [['py','-3.11'],['py','-3.12'],['py','-3.13']]
    candidates += [[p] for p in (shutil.which('python3.11'),shutil.which('python3.12'),shutil.which('python3.13'),shutil.which('python3'),shutil.which('python')) if p]
    for command in candidates:
        try:
            r = subprocess.run(command+['-c','import sys; raise SystemExit(not ((3,10) <= sys.version_info[:2] < (3,14)))'], capture_output=True)
            if r.returncode == 0: return command
        except OSError: pass
    raise RuntimeError('Python 3.10–3.13 gerekli. https://www.python.org/downloads/ adresinden Python 3.11 veya 3.12 kurun.')


def read_json(path):
    try: return json.loads(path.read_text(encoding='utf-8'))
    except (OSError,ValueError): return {}


def main():
    parser = argparse.ArgumentParser(description='Dilce · Parakeet v3 + OPUS-MT')
    parser.add_argument('--runtime-dir')
    parser.add_argument('--models-dir')
    parser.add_argument('--accelerator',choices=['auto','cpu','cuda','mlx'],default='auto')
    parser.add_argument('--prepare-only',action='store_true')
    parser.add_argument('--no-browser',action='store_true')
    parser.add_argument('--repair',action='store_true',help='Paketleri yeniden kurar; model dosyalarını silmez')
    parser.add_argument('--verify-models',action='store_true')
    parser.add_argument('--port',type=int,default=8765)
    args = parser.parse_args()
    for option,filename in ((args.runtime_dir,'.local-runtime.json'),(args.models_dir,'.model-storage.json')):
        if option:
            (ROOT/filename).write_text(json.dumps({'path':str(Path(option).expanduser().resolve())}),encoding='utf-8')
    check_model_storage()
    location = runtime_dir(); location.mkdir(parents=True,exist_ok=True)
    python = location/'venv'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    marker = location/'packages.json'
    previous = read_json(marker)
    apple = sys.platform=='darwin' and platform.machine().lower() in ('arm64','aarch64')
    if args.accelerator=='mlx' and not apple:
        raise RuntimeError('MLX yalnız Apple Silicon Mac içindir. CPU veya NVIDIA CUDA seçin.')
    flavor = args.accelerator if args.accelerator in ('cpu','cuda') else previous.get('accelerator','cpu')
    if sys.platform=='darwin': flavor='cpu'
    if flavor=='cuda':
        from hardware_info import nvidia_cards
        if not nvidia_cards(): raise RuntimeError('NVIDIA sürücüsü/nvidia-smi bulunamadı. Sürücüyü kurun veya --accelerator cpu kullanın.')
    fingerprint = hashlib.sha256(((ROOT/'requirements.txt').read_text()+'torch>=2.6,<3|'+flavor).encode()).hexdigest()
    env = dict(os.environ,DILCE_RUNTIME_DIR=str(location),HF_HUB_DISABLE_TELEMETRY='1',PYTHONUNBUFFERED='1')
    # Keep model download caches next to the chosen model drive, not in the home folder.
    env['HF_HOME']=str(check_model_storage()/'.cache/huggingface')
    if not python.is_file():
        print('Özel Python ortamı hazırlanıyor…',flush=True)
        run(compatible_python()+['-m','venv',location/'venv'])
    if args.repair or previous.get('fingerprint')!=fingerprint:
        print('Çalışma paketleri kuruluyor. İlk kurulum birkaç dakika sürebilir…',flush=True)
        run([python,'-m','pip','install','--upgrade','pip'],env)
        if sys.platform=='darwin':
            run([python,'-m','pip','install','torch>=2.6,<3'],env)
        else:
            index='https://download.pytorch.org/whl/cu128' if flavor=='cuda' else 'https://download.pytorch.org/whl/cpu'
            options=['--force-reinstall','--no-cache-dir'] if previous.get('accelerator')!=flavor or args.repair else []
            run([python,'-m','pip','install',*options,'torch>=2.6,<3','--index-url',index],env)
        run([python,'-m','pip','uninstall','-y','onnxruntime-gpu'],env)
        run([python,'-m','pip','install','-r',ROOT/'requirements.txt'],env)
        if flavor=='cuda':
            run([python,'-m','pip','uninstall','-y','onnxruntime'],env)
            run([python,'-m','pip','install','onnxruntime-gpu==1.23.2'],env)
        marker.write_text(json.dumps({'fingerprint':fingerprint,'accelerator':flavor}),encoding='utf-8')
    profiles=['cpu','translation','vad']
    if flavor=='cuda': profiles.append('cuda')
    if apple and args.accelerator in ('auto','mlx'):
        mlx_python=location/'mlx-venv/bin/python'
        try:
            if not mlx_python.is_file():
                run([python,'-m','venv',mlx_python.parent.parent],env)
            mlx_marker=location/'mlx-packages-v1.txt'
            if args.repair or not mlx_marker.is_file():
                run([mlx_python,'-m','pip','install','parakeet-mlx==0.7.0'],env)
                run([mlx_python,'-c','import mlx.core, parakeet_mlx'],env)
                mlx_marker.write_text('parakeet-mlx==0.7.0',encoding='utf-8')
            (ROOT/'.accelerated-runtime.json').write_text(json.dumps({'python':str(mlx_python)}),encoding='utf-8')
            profiles.append('mlx')
        except (OSError,subprocess.CalledProcessError):
            if args.accelerator=='mlx': raise
            print('Apple GPU paketi kurulamadı; Parakeet CPU ile devam ediliyor. Tekrar denemek için --repair kullanabilirsiniz.',flush=True)
            (ROOT/'.accelerated-runtime.json').unlink(missing_ok=True)
    print('Model konumu: '+str(check_model_storage()),flush=True)
    command=[python,ROOT/'prepare_models.py']
    for profile in profiles: command+=['--profile',profile]
    if args.verify_models: command+=['--verify']
    run(command,env)
    if args.prepare_only:
        print('Kurulum tamamlandı. Baslat dosyasıyla açabilirsiniz.',flush=True)
        return 0
    command=[python,ROOT/'server.py','--port',str(args.port)]
    if args.no_browser: command.append('--no-browser')
    run(command,env)
    return 0


if __name__=='__main__':
    try: raise SystemExit(main())
    except KeyboardInterrupt: print('\nDilce kapatıldı.')
    except (OSError,RuntimeError,subprocess.CalledProcessError) as exc:
        print('\nKurulum tamamlanamadı: %s\nİnterneti, model diskini ve boş alanı kontrol edin. README.md dosyasındaki sorun çözme bölümüne bakın.'%exc)
        raise SystemExit(1)
