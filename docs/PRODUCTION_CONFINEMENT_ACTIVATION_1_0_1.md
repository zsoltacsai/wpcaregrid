# Production confinement activation — admission 1.0.1 / helper 2.1.24

This is the successor sequence to
[`docs/PRODUCTION_CONFINEMENT_ACTIVATION_1_0_0.md`](PRODUCTION_CONFINEMENT_ACTIVATION_1_0_0.md).
It is a root-console plan. Nothing in this document is executed by source tests
and no step is implied to have happened yet.

The measured production proof, evidence bundle, 1.0.31/1.0.30 packages and
1.0.0 admission package do not change. 1.0.1 only fixes the machine-id bytes
that 1.0.0 stripped, and 1.0.32 only reconciles the exact installed 2.1.21
build. No route, database, worker or scheduler fence is opened here.

## 0. Preconditions

- root console on `stg1.wpcaregrid.com`; no delegated sudo;
- raw `/etc/machine-id` SHA-256 is
  `23d9cc186d6483dd3a754e2648d6fb3adb3032f69435b83313a4fa139f2cd310`
  (the file includes the trailing newline);
- `/usr/local/libexec/wpcaregrid-php-fpm-confinement/{1.0.31,1.0.30}` staged
  root-owned and already verified;
- `wpcg-production-admission` 1.0.0 record remains installed for audit;
- helper 2.1.22 remains installed disabled and untouched.

## 1. Stage admission 1.0.1 (source-only install)

Stage the reviewed directory as root-owned `0755`, files `0644`:

```sh
HERE=/usr/local/libexec/wpcg-production-admission/1.0.1
install -d -o root -g root -m 0755 "$HERE"
install -o root -g root -m 0644 deploy/php-fpm-confinement/production-admission/1.0.1/PINS.json "$HERE/"
install -o root -g root -m 0644 deploy/php-fpm-confinement/production-admission/1.0.1/ADMISSION.json "$HERE/"
install -o root -g root -m 0644 deploy/php-fpm-confinement/production-admission/1.0.1/README.md "$HERE/"
install -o root -g root -m 0644 deploy/php-fpm-confinement/production-admission/1.0.1/admission.py "$HERE/"
install -o root -g root -m 0644 deploy/php-fpm-confinement/production-admission/1.0.1/SHA256SUMS "$HERE/"
(cd "$HERE" && sha256sum -c --strict SHA256SUMS)
```

Expected file SHA-256:
`8ce3ba47eb1e6912dca206ed1f08f6907ab906a20fdda39a772ed8b5c21bfb06`.
Expected record digest:
`3f56eede898ebb576694048154b0c2b0e8b800e7f8e2a96aefc4bcac1854b35a`.

## 2. Install the 1.0.1 record

The record is committed canonical JSON. Install it with a no-overwrite root
install; do not build it on the host unless re-verifying the evidence bundle:

```sh
install -o root -g root -m 0644 -- \
  deploy/php-fpm-confinement/production-admission/1.0.1/ADMISSION.json \
  /etc/wpcaregrid-deploy/production-confinement-admission-1.0.1.json
sha256sum /etc/wpcaregrid-deploy/production-confinement-admission-1.0.1.json
```

The installed record must be `root:root 0644`, one link, on a root-owned
non-writable parent chain.

## 3. Host check — the fix this version exists for

```sh
BUNDLE=/root/wpcg-reviewed-bundle-2e4f4ab7
python3 -I -B /usr/local/libexec/wpcg-production-admission/1.0.1/admission.py check \
  --record /etc/wpcaregrid-deploy/production-confinement-admission-1.0.1.json \
  --evidence-dir "$BUNDLE" \
  --package /usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.31 \
  --service-package /usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.30 \
  --host-check
```

The `check` subcommand accepts `--evidence-dir`, `--package` and `--service-package`
without requiring them, but supplying all three forces the record, evidence bundle,
package tree and service source to be re-verified rather than only checking the
record's own digests. Omit them only for a record-only inspection; the host check
above is the admission step and must include them.

Expected: `ADMISSION_CHECK=PASS … host_checked=True`.

A stripped machine-id pin is refused with `host_machine_id_mismatch`; there is
no alternate-hash acceptance. A different hostname/arch/kernel or a closed
window is refused with its own stable code.

## 4. Install helper 2.1.24 disabled

Follow [`docs/PRODUCTION_HELPER_INSTALL_2_1_24.md`](PRODUCTION_HELPER_INSTALL_2_1_24.md).
Helper 2.1.23 remains installed, disabled and byte-identical.
Expected:

```text
INSTALL=PASS
PRODUCTION_PROFILE=DISABLED
ADMISSION_RECORD=EXACT
ADMISSION_CONSUMPTION=PINNED_ADMISSION_CONSUMER
seccomp_filter_state=EXACT   # if the 2.1.21 filter was already present
```

The existing shared BPF must be left with the same inode and bytes. A second
`--verify` run must be `INSTALL=NO_OP`.

## 5. Reconcile the cutover verifier

Use cutover 1.0.32 and read
[`docs/PRODUCTION_HELPER_INSTALL_2_1_21_COMPAT.md`](PRODUCTION_HELPER_INSTALL_2_1_21_COMPAT.md).
The installed 2.1.21 build is accepted only through the exact compatible
identity pin; the reviewed identity remains primary. `verify` must be
read-only and must not delete or repair any helper file.

## 6. Still separate, still not done here

The remaining production launch gates from the 1.0.0 document are unchanged:

- enabled schema-2 policy and its measured worker/scheduler/Phase B values;
- two Production Supervisor programs and one scheduler timer, masked plus
  exact fence markers;
- Phase B policy approval;
- real application bootstrap/release and database migrations;
- isolated restore rehearsal;
- route-open decision and functional checks.

See [`docs/PRODUCTION_LAUNCH_NEXT_PLAN.md`](PRODUCTION_LAUNCH_NEXT_PLAN.md) for
the concrete next source/launch order.
