"""Reproduce Windows pipe encodings without requiring Windows hardware."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


class EncodingTests(unittest.TestCase):
    def run_legacy_pipe(self, arguments, input_data=None):
        env = dict(os.environ, PYTHONIOENCODING='cp1252', PYTHONUTF8='0')
        result = subprocess.run([sys.executable, *arguments], cwd=str(ROOT), env=env, input=input_data,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr.decode('utf-8', 'replace'))
        return result.stdout.decode('utf-8')

    def test_launcher_help_is_utf8_under_legacy_windows_encoding(self):
        output = self.run_legacy_pipe(['bootstrap.py', '--help'])
        self.assertIn('Parakeet', output)
        self.assertIn('silmez', output)

    def test_worker_preserves_turkish_text_in_json_pipe(self):
        source = "import model_worker; model_worker.emit({'result': '\u0130\u011fd\u0131r T\u00fcrk\u00e7e'})"
        output = self.run_legacy_pipe(['-c', source])
        self.assertEqual(json.loads(output)['result'], 'İğdır Türkçe')

    def test_worker_reads_and_writes_utf8_requests_with_legacy_pipe_setting(self):
        source = (
            "import model_worker\n"
            "class Echo:\n"
            " def __init__(self, config): pass\n"
            " def perform(self, request): return request['text']\n"
            "model_worker.Worker = Echo\n"
            "model_worker.main()\n"
        )
        requests = [{'action':'load', 'config':{}}, {'action':'echo', 'text':'İğdır Türkçe'}]
        payload = ''.join(json.dumps(r, ensure_ascii=False)+'\n' for r in requests).encode('utf-8')
        output = self.run_legacy_pipe(['-c', source], input_data=payload)
        self.assertEqual(json.loads(output.splitlines()[1])['result'], 'İğdır Türkçe')


if __name__ == '__main__':
    unittest.main()
