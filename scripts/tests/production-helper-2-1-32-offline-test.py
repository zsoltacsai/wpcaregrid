#!/usr/bin/env python3
import hashlib
import importlib.util
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
import release_evidence_bundle as E
spec=importlib.util.spec_from_file_location('offline_helper_test',ROOT/'scripts/deployment_backend_v2_1_32.py')
B=importlib.util.module_from_spec(spec);sys.modules[spec.name]=B;spec.loader.exec_module(B)

class OfflineTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  key=Path(self.tmp.name)/'key';pub=Path(self.tmp.name)/'pub'
  subprocess.run(['openssl','genpkey','-algorithm','ED25519','-out',str(key)],check=True,capture_output=True)
  subprocess.run(['openssl','pkey','-in',str(key),'-pubout','-out',str(pub)],check=True,capture_output=True)
  self.key=key;self.pub=pub.read_bytes();self.path='/repos/zsoltacsai/wpcaregrid';self.sha='a'*40
  self.raw=E.seal(application_sha=self.sha,responses={self.path:{'id':1}},private_key=key)
  B._OFFLINE_APPLICATION_SHA=None;B._OFFLINE_VERIFIED=None
  self.stack=[]
  for name,value in [('_OFFLINE_PUBLIC_KEY',self.pub),('_OFFLINE_PUBLIC_KEY_SHA256',hashlib.sha256(self.pub).hexdigest())]:
   p=patch.object(B,name,value);p.start();self.addCleanup(p.stop)
  def read(path,**kwargs):
   self.assertEqual(str(path),'/etc/wpcaregrid-deploy/release-evidence.json')
   self.assertEqual(kwargs['expected_uid'],0);self.assertEqual(kwargs['expected_mode'],0o600)
   return self.raw
  p=patch.object(B,'_read_regular_nofollow',side_effect=read);p.start();self.addCleanup(p.stop)
  p=patch.object(socket.socket,'connect',side_effect=AssertionError('unexpected network'));p.start();self.addCleanup(p.stop)
 def test_valid_local_response(self):
  B._offline_bind_subject(self.sha);self.assertEqual(B._github_json(self.path),{'id':1})
 def test_missing_response_refuses_without_online_fallback(self):
  B._offline_bind_subject(self.sha)
  with self.assertRaisesRegex(B.DeployRefused,'offline_release_evidence_invalid'):B._github_json(self.path+'/missing')
 def test_subject_must_be_bound(self):
  with self.assertRaisesRegex(B.DeployRefused,'offline_subject_missing'):B._github_json(self.path)
 def test_subject_cannot_change(self):
  B._offline_bind_subject(self.sha)
  with self.assertRaisesRegex(B.DeployRefused,'offline_subject_changed'):B._offline_bind_subject('b'*40)
 def test_tampered_envelope_refuses(self):
  B._offline_bind_subject(self.sha);self.raw=self.raw.replace(b'"id":1',b'"id":2')
  with self.assertRaisesRegex(B.DeployRefused,'offline_release_evidence_invalid'):B._github_json(self.path)
 def test_cached_evidence_still_expires(self):
  B._offline_bind_subject(self.sha);B._github_json(self.path)
  with patch.object(B.time,'time',return_value=time.time()+3700):
   with self.assertRaisesRegex(B.DeployRefused,'offline_release_evidence_invalid'):B._github_json(self.path)
 def test_changed_bytes_are_reverified_after_cache(self):
  B._offline_bind_subject(self.sha);B._github_json(self.path)
  self.raw=self.raw.replace(b'"id":1',b'"id":2')
  with self.assertRaisesRegex(B.DeployRefused,'offline_release_evidence_invalid'):B._github_json(self.path)

if __name__=='__main__':unittest.main(verbosity=2)
