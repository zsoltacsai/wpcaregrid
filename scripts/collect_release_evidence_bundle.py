#!/usr/bin/env python3
"""Collect authenticated GitHub evidence with the pinned helper's real checks.

Signing is a separate explicit step. No production host mutation or deployment.
"""
import argparse
from dataclasses import replace
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from release_evidence_bundle import canonical, seal

BACKEND_SHA256 = '4f7a2359b2df08be8b71bd5c4352399513fdfaab735491ba425472e9c066f417'


def collect(application_sha, backend_path, gh):
    raw = backend_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != BACKEND_SHA256:
        raise ValueError('collector_backend_pin_invalid')
    spec = importlib.util.spec_from_file_location('offline_evidence_backend', backend_path)
    backend = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = backend
    spec.loader.exec_module(backend)
    responses = {}

    def fetch(path, *, timeout=6.0, max_bytes=4_000_000):
        if not (path == '/repos/zsoltacsai/wpcaregrid' or path.startswith('/repos/zsoltacsai/wpcaregrid/')):
            raise ValueError('collector_request_scope_invalid')
        # Never pass or print a token. gh uses the operator's existing login.
        result = subprocess.run([gh, 'api', '--hostname', 'github.com', path,
                                 '-H', 'Accept: application/vnd.github+json'],
                                capture_output=True, timeout=max(30, timeout), check=False)
        if result.returncode or len(result.stdout) > max_bytes:
            raise ValueError('collector_authenticated_fetch_failed')
        value = json.loads(result.stdout)
        if path in responses and canonical(responses[path]) != canonical(value):
            raise ValueError('collector_evidence_changed')
        responses[path] = value
        return value

    backend._github_json = fetch
    profile = replace(backend.STAGING_NEXT_PROFILE, name="production", test_only=False)
    backend._verify_primary_ci_and_reviews(profile, application_sha)
    tree = backend._github_primary_tree(profile, application_sha)
    # Include every migration blob so planning and release inventory can replay
    # the same exact Git identities without any subsequent network request.
    backend._bootstrap_full_inventory(
        tree, lambda path, blob: backend._bootstrap_git_blob(profile, blob))
    return responses


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('application_sha')
    parser.add_argument('--backend', type=Path, default=Path(__file__).with_name('deployment_backend_v2_1_28.py'))
    parser.add_argument('--gh', default='gh')
    parser.add_argument('--private-key', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    started = int(time.time())
    responses = collect(args.application_sha, args.backend, args.gh)
    # Collection time consumes the validity window; signing never refreshes it.
    raw = seal(application_sha=args.application_sha, responses=responses,
               private_key=args.private_key, now=started)
    if int(time.time()) >= started + 1800:
        raise ValueError('collector_window_expired')
    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    print('SIGNED_EVIDENCE_COLLECTED', len(responses), hashlib.sha256(raw).hexdigest())


if __name__ == '__main__':
    main()


def verify_replay(document, backend_path):
    """Re-run the unchanged helper admission with no network transport available."""
    from release_evidence_bundle import response
    raw = backend_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != BACKEND_SHA256:
        raise ValueError('collector_backend_pin_invalid')
    spec = importlib.util.spec_from_file_location('offline_replay_backend', backend_path)
    backend = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = backend
    spec.loader.exec_module(backend)
    backend._github_json = lambda path, **kwargs: response(document, path)
    profile = replace(backend.STAGING_NEXT_PROFILE, name='production', test_only=False)
    sha = document['application_sha']
    backend._verify_primary_ci_and_reviews(profile, sha)
    tree = backend._github_primary_tree(profile, sha)
    backend._bootstrap_full_inventory(tree, lambda path, blob: backend._bootstrap_git_blob(profile, blob))
