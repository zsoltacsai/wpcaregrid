# Gate 2 1.0.30 permission normalization

Mode-only successor for the exact 1.0.30 package and strict runner. pins.json
binds both full trees, every file's bytes/Git mode and all directory modes.

Run after staging both artifacts, before acceptance-post.py. The stage verifies
all content, ownership, types, link counts and safe ancestors before chmod. It
never repairs content, ownership, fixture paths, host helper directories or TLS.
A mismatch refuses before any mode change. Successful reports bind both trees.

```sh
python3 -I -B normalize-permissions.py --package-dir /absolute/package \
  --runner-dir /absolute/runner --report /root/evidence/permissions.json
```

1.0.29 and helper 2.1.19 remain unchanged. Artifact integration pins are in the
repository's deploy/release-manifests/confinement-gate2-1.0.30.json. Refer to
PHP_FPM_CONFINEMENT_GATE2_1_0_30.md for provenance limitations and host prerequisites.

1.0.30 is side-by-side, not yet helper-integrated; its manifest supplies
integration input pins only. Helper 2.1.19 still selects 1.0.29.
