#!/bin/bash
# DISPOSABLE_TEST_ONLY: the package's own guest-run.sh, with tool-test.py in place of the full integration test.
set -eu
D=/opt/wpcg-src/deploy/php-fpm-confinement
python3 - "$D/1.0.31/vm/guest-run.sh" /run/wpcg-guest-tool.sh "$D/kernel-rehearsal/tool-test.py" <<'PY'
import sys
source, target, test = sys.argv[1:]
text = open(source).read()
old = '''python3 vm-integration.py -v \\
        KernelIntegration.test_complete_owned_abc_collection ;;'''
assert text.count(old) == 1
open(target, 'w').write(text.replace(old, 'python3 %s ;;' % test))
PY
exec bash /run/wpcg-guest-tool.sh
