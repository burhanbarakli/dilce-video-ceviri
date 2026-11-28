"""Reproduce Windows pipe encodings without requiring Windows hardware."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


class EncodingTests(unittest.TestCase):
    def run_legacy_pipe(self, arguments):
        env = dict(os.environ, PYTHONIOENCODING='cp1252', PYTHONUTF8='0')
        result = subprocess.run([sys.executable, *arguments], cwd=str(ROOT), env=env,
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


if __name__ == '__main__':
    unittest.main()
