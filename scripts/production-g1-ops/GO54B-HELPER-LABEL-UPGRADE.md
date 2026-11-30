# GO-5.4b — exact AppArmor label matcher update

This versioned transaction changes only the installed G1 helper and its source
manifest. It accepts the exact installed GO-5.4a pair (`9ff1b969…` / `25d84467…`)
and installs the reviewed matcher pair (`08f82f00…` / `80e6b4da…`). The contract
and both generated AppArmor profiles must already match their exact pins.

The transaction requires both dedicated MySQL units to be inactive and verifies
the `mysql.service` MainPID, full content fingerprints and safe metadata of both G1 datadirs, and both error logs before
and after publication. It uses the shared GO-5.4a `/run/wpcaregrid-go54a-apparmor.lock` lock and a durable
journal, atomic file replacement, static helper verification, and rollback on failure. It never starts
or initializes MySQL, reloads AppArmor, or changes the datadirs, logs, contract,
systemd configuration, profiles, or the general `mysql.service`.

The package is retrieved only from reviewed source commit
`ca2536b2574eca6fb0260b819e074b383b003304` and is validated against hard-coded hashes. Because the fetch and updater scripts are
new toolkit files, acquire those scripts from that exact commit over HTTPS and
verify their independently reviewed SHA-256 values before executing either one.
The root helper then re-validates the package, installed baseline, protected
files, inactive units, and data/log fingerprints.
The updater is a prerequisite for a later separately authorized G1 start and
read-only runtime acceptance; it is not itself a database or application release.
If a valid interrupted journal exists, it recovers the known transaction to OLD
and then performs a fresh update in the same invocation; plain `PASS` means the
new pair passed its post-write verification. A fully committed journal with NEW
files returns `PASS;NOTE=already_upgraded` after independent re-verification.

From the root console, use the exact reviewed source commit below and acquire
the two scripts from it. Do not execute either file until both checksum checks
pass:

```sh
M=ca2536b2574eca6fb0260b819e074b383b003304
BASE="https://raw.githubusercontent.com/zsoltacsai/wpcaregrid/$M/scripts/production-g1-ops"
curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
  --tlsv1.2 --max-time 60 -o /root/go54b-fetch-label-helper.sh \
  "$BASE/go54b-fetch-label-helper.sh"
curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
  --tlsv1.2 --max-time 60 -o /root/go54b-upgrade-label-helper.py \
  "$BASE/go54b-upgrade-label-helper.py"
printf '%s  %s\n' \
  e985efac2dba6a4f543e19d32a520512216a1ff0a6eab53943d9eb6ef4918df4 /root/go54b-fetch-label-helper.sh \
  ad563cd9dab7fdde6ade4966087c20ca71d855f9694c03d8bafd5c9109304366 /root/go54b-upgrade-label-helper.py \
  | sha256sum -c --strict -
chmod 0700 /root/go54b-fetch-label-helper.sh /root/go54b-upgrade-label-helper.py
bash /root/go54b-fetch-label-helper.sh "$M"
python3 -I -B /root/go54b-upgrade-label-helper.py \
  /root/wpcg-go54b-label-helper-<commit-short-sha>
```

The `sha256sum` output must be exactly two `OK` lines. The fetcher downloads the
four-file payload from the same commit and independently verifies the pinned
manifest, file hashes, ownership, and modes before promoting it from its
`incoming-UNVERIFIED` directory.

Expected transaction result: `G1_GO54B_LABEL_HELPER_UPGRADE=PASS`. Any `STOP`
result must be resolved from its exact code and transaction journal before a
service start is attempted.
