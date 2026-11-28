#!/usr/bin/env python3
"""Download pinned model files, validate size/SHA-256 and atomically mark ready."""
import argparse
import hashlib
import json
import os
from model_catalog import MANIFEST, profile_path, profile_ready
from runtime_config import check_model_storage


def verify(path, spec):
    for name, info in spec['files'].items():
        file = path / name
        if not file.is_file() or file.stat().st_size != info['bytes']:
            raise RuntimeError('Model dosyası eksik veya bozuk: ' + name)
        if 'sha256' in info:
            sha = hashlib.sha256()
            with file.open('rb') as source:
                for block in iter(lambda: source.read(4 * 1024 ** 2), b''):
                    sha.update(block)
            if sha.hexdigest() != info['sha256']:
                raise RuntimeError('Model doğrulaması başarısız: ' + name)


def install(profile, force_verify=False):
    check_model_storage()
    spec, path = MANIFEST[profile], profile_path(profile)
    if profile_ready(profile):
        if force_verify: verify(path, spec)
        print('Hazır: ' + profile, flush=True)
        return
    os.environ.pop('HF_HUB_OFFLINE', None)
    os.environ.pop('TRANSFORMERS_OFFLINE', None)
    os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
    from huggingface_hub import snapshot_download
    size = sum(info['bytes'] for info in spec['files'].values()) / 1e6
    print('İndiriliyor: %s · %.0f MB → %s' % (profile, size, path), flush=True)
    snapshot_download(spec['repo'], revision=spec['revision'], local_dir=str(path), allow_patterns=list(spec['files']), max_workers=2)
    print('Dosyalar doğrulanıyor: ' + profile, flush=True)
    verify(path, spec)
    marker = path / '.complete.tmp'
    marker.write_text(json.dumps({'repo':spec['repo'], 'revision':spec['revision']}), encoding='utf-8')
    os.replace(str(marker), str(path / '.complete.json'))


def main():
    parser = argparse.ArgumentParser(description='Parakeet + OPUS-MT indiricisi')
    parser.add_argument('--profile', choices=tuple(MANIFEST), action='append')
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    for profile in args.profile or ('cpu','translation'):
        install(profile, args.verify)
    print('Modeller hazır. Çeviri çevrimdışı çalışabilir.', flush=True)


if __name__ == '__main__':
    main()
