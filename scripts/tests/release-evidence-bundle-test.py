#!/usr/bin/env python3
"""Real Ed25519 verification, subject/window binding and malformed-input refusals."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import release_evidence_bundle as B

class BundleTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.key=Path(self.tmp.name)/'key';self.pub=Path(self.tmp.name)/'pub'
        subprocess.run(['openssl','genpkey','-algorithm','ED25519','-out',str(self.key)],check=True,capture_output=True)
        subprocess.run(['openssl','pkey','-in',str(self.key),'-pubout','-out',str(self.pub)],check=True,capture_output=True)
        self.args=dict(application_sha='a'*40,public_key=self.pub,public_key_sha256=hashlib.sha256(self.pub.read_bytes()).hexdigest(),now=100)
        self.raw=B.seal(application_sha='a'*40,responses={'/repos/zsoltacsai/wpcaregrid':{'id':1}},private_key=self.key,now=100)
    def test_roundtrip_and_detached_response(self):
        d=B.verify(self.raw,**self.args);r=B.response(d,'/repos/zsoltacsai/wpcaregrid');r['id']=2
        self.assertEqual(B.response(d,'/repos/zsoltacsai/wpcaregrid')['id'],1)
    def test_tampered_payload(self):
        with self.assertRaisesRegex(B.BundleRefused,'signature'):B.verify(self.raw.replace(b'"id":1',b'"id":2'),**self.args)
    def test_wrong_subject(self):
        with self.assertRaisesRegex(B.BundleRefused,'subject'):B.verify(self.raw,**{**self.args,'application_sha':'b'*40})
    def test_expired_and_future(self):
        for now in [99,1900,2000]:
            with self.subTest(now=now),self.assertRaisesRegex(B.BundleRefused,'window'):B.verify(self.raw,**{**self.args,'now':now})
    def test_wrong_key_pin(self):
        with self.assertRaisesRegex(B.BundleRefused,'key_pin'):B.verify(self.raw,**{**self.args,'public_key_sha256':'0'*64})
    def test_wrong_signature(self):
        d=json.loads(self.raw);d['signature']='AA=='
        with self.assertRaisesRegex(B.BundleRefused,'signature'):B.verify(B.canonical(d),**self.args)
    def test_duplicate_envelope_keys(self):
        with self.assertRaises(B.BundleRefused):B.verify(b'{"payload":{},"payload":{}}',**self.args)
    def test_missing_response_never_falls_back_to_network(self):
        d=B.verify(self.raw,**self.args)
        with self.assertRaisesRegex(B.BundleRefused,'response_missing'):B.response(d,'/repos/zsoltacsai/wpcaregrid/missing')
    def test_foreign_repository_is_not_signable(self):
        with self.assertRaisesRegex(B.BundleRefused,'response_invalid'):B.seal(application_sha='a'*40,responses={'/repos/foreign/repo':{}},private_key=self.key,now=100)
    def test_excessive_validity_is_not_signable(self):
        with self.assertRaisesRegex(B.BundleRefused,'window'):B.seal(application_sha='a'*40,responses={'/repos/zsoltacsai/wpcaregrid':{}},private_key=self.key,now=100,lifetime=3601)

if __name__=='__main__':unittest.main(verbosity=2)
