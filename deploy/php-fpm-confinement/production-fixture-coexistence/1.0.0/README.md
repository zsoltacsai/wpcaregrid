# Existing credential coexistence for production fixtures 1.0.31

This versioned provisioning companion preserves the real canonical Phase B
credential at `/etc/wpcaregrid-deploy/credentials/production-database-2.0.0.json`.
It never opens, hashes, moves, rewrites, chmods or deletes that file. Missing,
non-regular, linked, non-root, non-0600, empty, oversized or insecure-parent
credentials refuse before any fixture mutation. Metadata identity is checked
before and after every operation, including failure paths.

The companion verifies the exact 1.0.31 SHA256SUMS digest and fixture-module
hash before importing the root-owned package. It excludes exactly the credential
entry from the provisioning inventory; all other original fixture checks and
lifecycle operations run unchanged. The collector, verifier, matrix and original
1.0.31 package are unchanged. This is provisioning, never admission or a PASS.

Root-console commands (after source review and staging this companion root-owned):

```
python3 fixtures.py check --package /root/wpcg-composite-1.0.31-2e4f4ab7/deploy/php-fpm-confinement/1.0.31
python3 fixtures.py prepare --package /root/wpcg-composite-1.0.31-2e4f4ab7/deploy/php-fpm-confinement/1.0.31
# Existing bounded production-canary lifecycle and supervised collection follow.
# Always revert the bounded canary, then:
python3 fixtures.py revert --package /root/wpcg-composite-1.0.31-2e4f4ab7/deploy/php-fpm-confinement/1.0.31
```

Do not use the old fixture revert against a real credential: it correctly refuses
the collision. Use this companion consistently for check/prepare/revert. Retain
its source digest with the new collection receipt. New host evidence and a
successor admission are required after the kernel/package update; old evidence
and admission remain immutable.
