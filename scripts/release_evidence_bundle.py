#!/usr/bin/env python3
"""Signed, expiring transport for release evidence; not deployment authority.

The caller must still execute the versioned helper's semantic admission checks.
The verification key is supplied by the trusted consumer, never by the bundle.
"""
import base64
import hashlib
import json
import re
import subprocess
import tempfile
import time
from pathlib import Path

MAX_BYTES = 16_000_000
MAX_LIFETIME = 3600
REPOSITORY = 'zsoltacsai/wpcaregrid'


class BundleRefused(ValueError):
    pass


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')


def _require(ok, reason):
    if not ok:
        raise BundleRefused(reason)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result, 'bundle_duplicate_key')
        result[key] = value
    return result


def _crypto(args, data, signature=None):
    with tempfile.TemporaryDirectory(prefix='wpcg-evidence-') as directory:
        payload = Path(directory) / 'payload'
        payload.write_bytes(data)
        argv = ['/usr/bin/openssl', 'pkeyutl', *args, '-rawin', '-in', str(payload)]
        if signature is not None:
            path = Path(directory) / 'signature'
            path.write_bytes(signature)
            argv += ['-sigfile', str(path)]
        result = subprocess.run(argv, capture_output=True, timeout=15, check=False)
        _require(result.returncode == 0, 'bundle_signature_invalid')
        return result.stdout


def seal(*, application_sha, responses, private_key, now=None, lifetime=1800):
    now = int(time.time()) if now is None else now
    _require(type(now) is int and type(lifetime) is int and 0 < lifetime <= MAX_LIFETIME,
             'bundle_window_invalid')
    document = {'schema': 1, 'repository': REPOSITORY, 'application_sha': application_sha,
                'issued_at': now, 'expires_at': now + lifetime, 'responses': responses}
    _validate(document, application_sha, now)
    payload = canonical(document)
    signature = _crypto(['-sign', '-inkey', str(private_key)], payload)
    return canonical({'payload': document, 'signature': base64.b64encode(signature).decode('ascii')}) + b'\n'


def _validate(document, application_sha, now):
    _require(isinstance(document, dict) and set(document) == {
        'schema', 'repository', 'application_sha', 'issued_at', 'expires_at', 'responses'},
        'bundle_contract_invalid')
    _require(document['schema'] == 1 and document['repository'] == REPOSITORY
             and re.fullmatch('[0-9a-f]{40}', application_sha) is not None
             and document['application_sha'] == application_sha, 'bundle_subject_invalid')
    issued, expiry = document['issued_at'], document['expires_at']
    _require(type(issued) is int and type(expiry) is int and issued <= now < expiry
             and 0 < expiry - issued <= MAX_LIFETIME, 'bundle_window_invalid')
    responses = document['responses']
    _require(isinstance(responses, dict) and 0 < len(responses) <= 1024, 'bundle_responses_invalid')
    for path, response in responses.items():
        _require(isinstance(path, str) and (path == '/repos/' + REPOSITORY
                 or path.startswith('/repos/' + REPOSITORY + '/'))
                 and not any(c in path for c in ('\r', '\n', '#', '\\'))
                 and isinstance(response, (dict, list)), 'bundle_response_invalid')


def verify(raw, *, application_sha, public_key, public_key_sha256, now=None):
    _require(isinstance(raw, bytes) and len(raw) <= MAX_BYTES, 'bundle_size_invalid')
    key = Path(public_key).read_bytes()
    _require(hashlib.sha256(key).hexdigest() == public_key_sha256, 'bundle_key_pin_invalid')
    try:
        envelope = json.loads(raw, object_pairs_hook=_unique)
        _require(isinstance(envelope, dict) and set(envelope) == {'payload', 'signature'},
                 'bundle_envelope_invalid')
        signature = base64.b64decode(envelope['signature'], validate=True)
    except (ValueError, TypeError, KeyError):
        raise BundleRefused('bundle_envelope_invalid') from None
    _require(len(signature) == 64, 'bundle_signature_invalid')
    # Verify against the exact bytes whose digest was pinned, avoiding a key-path re-read.
    with tempfile.TemporaryDirectory(prefix='wpcg-key-') as directory:
        pinned = Path(directory) / 'public.pem'
        pinned.write_bytes(key)
        _crypto(['-verify', '-pubin', '-inkey', str(pinned)], canonical(envelope['payload']), signature)
    _validate(envelope['payload'], application_sha, int(time.time()) if now is None else now)
    return envelope['payload']


def response(document, path):
    _require(path in document['responses'], 'bundle_response_missing')
    # Return detached values: consumers cannot mutate the verified snapshot.
    return json.loads(canonical(document['responses'][path]))
