import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import model_catalog
import prepare_models
from model_worker import token_words


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.content=b'fixed public model fixture'
        self.spec={'repo':'example/public-model','revision':'a'*40,'directory':'parakeet-onnx-int8','files':{'weights.bin':{'bytes':len(self.content),'sha256':hashlib.sha256(self.content).hexdigest()}}}
        self.catalog=patch.dict(model_catalog.MANIFEST,{'cpu':self.spec},clear=True)
        self.folder=patch.object(model_catalog,'models_dir',return_value=self.root)
        self.storage=patch.object(prepare_models,'check_model_storage',return_value=self.root)
        for p in (self.catalog,self.folder,self.storage):p.start()

    def tearDown(self):
        for p in (self.storage,self.folder,self.catalog):p.stop()
        self.temp.cleanup()

    def downloader(self, repo, **kwargs):
        target=Path(kwargs['local_dir']);target.mkdir(parents=True,exist_ok=True)
        (target/'weights.bin').write_bytes(self.content)

    def test_pinned_download_becomes_ready_and_is_not_repeated(self):
        download=Mock(side_effect=self.downloader)
        with patch.dict(sys.modules,{'huggingface_hub':SimpleNamespace(snapshot_download=download)}):
            prepare_models.install('cpu')
            self.assertTrue(model_catalog.profile_ready('cpu'))
            prepare_models.install('cpu')
        self.assertEqual(download.call_count,1)
        self.assertEqual(download.call_args.kwargs['revision'],'a'*40)
        self.assertEqual(download.call_args.kwargs['allow_patterns'],['weights.bin'])

    def test_corrupt_download_is_never_marked_ready(self):
        def corrupt(repo,**kwargs):
            self.downloader(repo,**kwargs)
            (Path(kwargs['local_dir'])/'weights.bin').write_bytes(b'x'*len(self.content))
        with patch.dict(sys.modules,{'huggingface_hub':SimpleNamespace(snapshot_download=corrupt)}):
            with self.assertRaisesRegex(RuntimeError,'doğrulaması'):
                prepare_models.install('cpu')
        self.assertFalse(model_catalog.profile_ready('cpu'))
        self.assertFalse((self.root/self.spec['directory']/'.complete.json').exists())

    def test_removed_file_invalidates_completed_profile(self):
        path=self.root/self.spec['directory'];path.mkdir()
        (path/'.complete.json').write_text(json.dumps({'revision':self.spec['revision']}))
        self.assertFalse(model_catalog.profile_ready('cpu'))

    def test_subword_tokens_preserve_text_and_word_boundaries(self):
        words=token_words(['▁Hel','lo',',','▁world','.'],[0,.1,.2,.6,.9],[.1,.2,.3,.9,1])
        self.assertEqual([w.word for w in words],[' Hello,',' world.'])
        self.assertEqual([(w.start,w.end) for w in words],[(0,.3),(.6,1)])


if __name__=='__main__':unittest.main()
