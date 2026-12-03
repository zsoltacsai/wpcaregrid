# 2.1.21 predecessor compatibility — exact identity, no deletion

This note reconciles the cutover `verify` refusal seen on 2026-12-03:

```text
CUTOVER verify: REFUSED helper-file-hash, helper-pin
root cause: installed 2.1.21 is source commit 7c7c0849
            environment contract ecfb43ab…, controller 50d812c3…
            reviewed 2.1.21 is 7131e4f6
            environment contract e1ee6bc9…, controller 5fb98008…
```

The installed helper is complete, disabled and working. It must not be deleted
merely to make a read-only verifier accept a later build.

## Two safe paths

### A. Keep the exact installed build (no host change)

Use cutover **1.0.32**:

```sh
BUNDLE=/root/wpcg-production-cutover-1.0.32
(cd "$BUNDLE" && sha256sum -c --strict SHA256SUMS)
python3 -I -B "$BUNDLE/cutover.py" verify \
  --package /usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.31 \
  --service-package /usr/local/libexec/wpcaregrid-php-fpm-confinement/1.0.30 \
  --receipt /var/lib/wpcaregrid-deploy/production-cutover-1.0.32
```

1.0.32 keeps the reviewed 2.1.21 identity as the primary pin and adds one
explicit compatible predecessor identity:

```text
id: 2.1.21-7c7c0849-installed-20261203
source commit: 7c7c0849034da84745c9542b31165f6db6a4e1f3
artifact: 1e8f0252c758dd22992d8303dc463459880029c5b1c0d3b42d011524359844bc
entrypoint: 0b8fcf02cad6f26bc177e99493456e7ca532b5c02ca1bb4494c0259c5dab311e
backend: c6a608889cd308e8e4c3282705a05fc85fffe85cf8aea0dbb3849a61ad793f96
transaction: a54132703aa5a0651945e5dcc752d7d33bbcc87f50006ff47ed34c3f07238f68
environment: ecfb43ab9d45b9275a1fab77736ae3d262ba3ebf09c71c08256bbd4c510cc9fc
review policy: 5559217003066b77fb2533c8a113fa6d19c497924add59e1db3e023641143d6f
controller: 50d812c30bdbc991d07993f4b1c2a93e86a2cb6e7b50d374fa09db10b24d73db
```

Matching requires **all six** file hashes/modes and **all** disabled-policy
pins. A mixed state is refused. The verifier is read-only: it does not move,
repair, reinstall or delete the helper.

### B. Install the reviewed 2.1.21 build (preferred for a fresh host)

On a host without 2.1.21, install the reviewed build from the exact root-owned
installer copy, disabled:

```sh
src=/home/deploy/.private/wpcg-production-helper-installer-2.1.21/install_production_helper_2_1_21.py
expected=b3a83354f3d9dd8cb08e604a16635a3148a328ec3ead27be364b02fc5e81c70e
d=$(/usr/bin/mktemp -d /root/wpcg-production-installer.XXXXXX)
trap '/usr/bin/rm -f -- "$d/install.py"; /usr/bin/rmdir -- "$d"' EXIT
test "$(/usr/bin/stat -c '%U:%G:%a' "$d")" = root:root:700
/usr/bin/install -o root -g root -m 700 -- "$src" "$d/install.py"
test "$(/usr/bin/sha256sum "$d/install.py" | /usr/bin/cut -d' ' -f1)" = "$expected"
/usr/bin/env -i /usr/bin/python3 -I "$d/install.py"
```

Expected `INSTALL=PASS`, `PRODUCTION_PROFILE=DISABLED`,
`PRODUCTION_SUDOERS=ABSENT` and `INSTALL=NO_OP` on a second run. This plan is
the same disabled install as the 1.0.31 cutover prerequisites; it adds no
sudoers rule and starts no service.

## What is not allowed

- Do not delete the installed 2.1.21 directory or its disabled policy just to
  satisfy a verifier.
- Do not symlink, copy over, or hand-edit a controller/environment contract to
  the reviewed hashes.
- Do not add a wildcard or "any 2.1.21" rule. Only the exact identity above is
  accepted, and only while every file and policy pin matches.
- Do not weaken the `enabled: false` requirement. Both identities are still
  refused when the policy is enabled.

## Tests

`scripts/tests/production-cutover-1-0-32-test.py` proves:

- the reviewed 2.1.21 identity still validates and is named `reviewed`;
- the exact 7c7c0849 identity validates and is named by its id;
- mixed files, mixed policy pins and foreign bytes are refused;
- both identities remain refused under an enabled policy;
- the 1.0.31 cutover bundle is byte-preserved.
