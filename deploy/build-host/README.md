# Build host: node without AVX2

Measured on the production VPS (QEMU CPU, no AVX/AVX2): the controller's `package` stage fails with
`frontend_build_failed` (SIGILL in the rolldown native binding). Helper 2.1.37 deliberately keeps the
build and the byte-for-byte comparison with the committed `public/build` tree; only the interpreter is
made runnable.

Install once, as root (this is host provisioning, not part of a release):

```sh
apt-get install -y qemu-user            # provides /usr/bin/qemu-x86_64
install -o root -g root -m 0755 deploy/build-host/wpcaregrid-node /usr/local/bin/node
```

Verify as the deploy user: `node --version` prints the distribution version, and
`cd <scratch> && npm ci && npm run build` finishes inside the controller limits (npm ci 300 s, build 180 s;
measured under emulation: see docs/PROJECT_STATUS.md). On a CPU that has AVX2 the wrapper execs
`/usr/bin/node` directly and the emulator is not used. Remove with `rm /usr/local/bin/node`.

A VM CPU model with AVX2 (host passthrough) makes the wrapper unnecessary.
