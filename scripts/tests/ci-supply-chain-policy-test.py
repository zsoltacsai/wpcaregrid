#!/usr/bin/env python3
"""Small repository-owned guard for the public CI trust boundary."""
import copy
import datetime
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github/workflows/ci.yml"


def validate_action_refs(content, label="workflow"):
    for line_number, line in enumerate(content.splitlines(), 1):
        match = re.match(r"\s*uses:\s*([^\s#]+)", line)
        if not match:
            continue
        reference = match.group(1)
        if reference.startswith("./"):
            continue
        assert re.fullmatch(r"[^@]+@[0-9a-fA-F]{40}", reference), f"mutable external action at {label}:{line_number}: {reference}"


def validate_run_expressions(content, label="workflow"):
    lines = content.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        match = re.match(r"^(\s*)run:\s*(.*)$", line)
        if not match:
            index += 1
            continue
        indent = len(match.group(1))
        block = [match.group(2)]
        index += 1
        while index < len(lines):
            candidate = lines[index]
            if candidate.strip() and len(candidate) - len(candidate.lstrip()) <= indent:
                break
            block.append(candidate)
            index += 1
        joined = "\n".join(block)
        assert not re.search(r"\$\{\{\s*github\.event\.", joined), f"untrusted event context interpolated into shell in {label}"


def assert_no_deployment(content):
    sanitized_lines = []
    for line in content.splitlines():
        stripped = line.strip()
        if re.match(r"^python3\s+-m\s+py_compile(?:\s+[^&;|`$]+)+$", stripped):
            continue
        sanitized_lines.append(line)
    sanitized = "\n".join(sanitized_lines)
    assert not re.search(r"(?i)\b(?:scripts/deploy-staging\.sh|deploy-production|deploy-staging)\b", sanitized), "deployment command introduced into CI workflow"


def validate_weekly_deployment_workflow(content):
    """Only the explicitly reviewed weekly workflow may reach existing controllers."""
    assert "pull_request:" not in content and "pull_request_target" not in content
    assert "permissions:\n  contents: read" in content
    assert "cancel-in-progress: false" in content
    assert "runs-on: [self-hosted, linux, wpcg-staging]" in content
    assert "runs-on: [self-hosted, linux, wpcg-production]" in content
    assert "vars.WPCG_WEEKLY_STAGING_ENABLED == 'true'" in content
    assert "vars.WPCG_STAGING_RECOVERY_GATE_READY == 'true'" in content
    for gate in ("WPCG_FIRST_PRODUCTION_LAUNCH_SHA", "WPCG_RECURRING_PRODUCTION_ENABLED",
                 "WPCG_PRODUCTION_RECOVERY_GATE_READY", "WPCG_PRODUCTION_ROLLBACK_READY",
                 "WPCG_PRODUCTION_INCIDENTS_CLEAR", "WPCG_SECURITY_HOTFIX_ENABLED"):
        assert gate in content, f"weekly production gate missing: {gate}"
    assert "production_deploy_controller.py sync" in content
    assert "deploy-staging.sh" in content
    assert "--environment production" in content and "--environment staging" in content
    assert "validate-recovery" in content
    assert "production_deploy_controller.py sync" in content
    assert "deployments: write" in content
    assert "workflow_dispatch" in content and "inputs.phase == 'production'" not in content, \
        "manual production deployment must remain unavailable"


def validate_workflow_controls(workflow):
    assert "pull_request_target" not in workflow, "pull_request_target is prohibited"
    assert re.search(r"(?m)^\s*pull_request:\s*$", workflow), "public PR CI trigger missing"
    assert "self-hosted" not in workflow, "untrusted PRs must not execute on persistent self-hosted runners"
    assert "secrets." not in workflow, "CI must not access repository or environment secrets"
    assert not re.search(r"(?i)actions/(?:upload|download)-artifact", workflow), "PR artifacts must not become release inputs"
    assert re.search(r"(?m)^permissions:\s*\n\s+contents:\s*read\s*$", workflow), "workflow token must remain contents: read"
    assert not re.search(r"(?m)^\s+(?:write-all|contents|actions|checks|pull-requests|deployments|id-token):\s*(?:write|write-all)\s*$", workflow), "unexpected token write permission"
    assert "name: Quality (lint, style, dependencies, build, secrets)" in workflow
    assert "name: Server tests (PHP ${{ matrix.php }}, mysql)" in workflow
    assert "php: ['8.5']" in workflow, "server PHP matrix must run only PHP 8.5"
    assert "PHP_VERSION: '8.5'" in workflow, "Quality runtime must use PHP 8.5"
    server = workflow.split("  server:" + chr(10), 1)[1].split("  sqlite_regressions:" + chr(10), 1)[0]
    assert "database:" not in server and "matrix.database" not in server, "obsolete Laravel matrix remains"
    mysql_service = re.search(
        r"(?ms)^      mysql:\n(.*?)(?=^      [A-Za-z0-9_-]+:\n|^    env:)", server
    )
    assert mysql_service and re.search(r"(?m)^        image: mysql:8\.4\s*$", mysql_service.group(1)), \
        "Laravel integration service must remain on the pinned MySQL 8.4 line"
    assert "CAREGRID_EXPECTED_DATABASE_DRIVER=mysql" in server and "CAREGRID_EXPECTED_DATABASE_VERSION=8.4" in server
    assert "scripts/tests/assert-ci-mysql-driver.php" in server
    assert "vendor/bin/phpunit -c phpunit.xml --fail-on-skipped" in server
    assert "Required MySQL process-concurrency gate" in server and "if: matrix.database" not in server
    for retained in ("S3-compatible test service (moto)", "SFTP test service", "migrate:rollback", "Production caches build", "HTTP smoke test"):
        assert retained in server, f"required integration coverage missing: {retained}"
    assert "php: ['8.2', '8.3', '8.4', '8.5']" in workflow, "customer PHP compatibility matrix incomplete"
    assert "wordpress: ['6.8', '7.1']" in workflow, "Connector WordPress compatibility fixtures incomplete"
    assert "database: [mysql57, mysql80, mysql, mariadb, mariadb114]" in workflow, "Connector SQL engine matrix incomplete"
    for fixture in ("'mysql:5.7'", "'mysql:8.0'", "'mysql:8.4'", "'mariadb:10.11'", "'mariadb:11.4'"):
        assert fixture in workflow, f"Connector SQL fixture image missing: {fixture}"
    for legacy_context in (
        "Connector tests in WordPress (PHP 8.4, sqlite)",
        "Connector tests in WordPress (PHP 8.4, mysql)",
        "Connector tests in WordPress (PHP 8.4, mariadb)",
    ):
        assert legacy_context in workflow, f"required protected-branch check context missing: {legacy_context}"
    for expected_fact in (
        'WP_CAREGRID_EXPECTED_PHP_BRANCH: ${{ matrix.php }}',
        'WP_CAREGRID_EXPECTED_WORDPRESS_BRANCH: ${{ matrix.wordpress }}',
        "WP_CAREGRID_EXPECTED_DATABASE: ${{ matrix.database == 'mariadb114' && 'mariadb' || (matrix.database == 'mysql57' || matrix.database == 'mysql80') && 'mysql' || matrix.database }}",
        "WP_CAREGRID_EXPECTED_DATABASE_BRANCH: ${{ matrix.database == 'mariadb114' && '11.4' || matrix.database == 'mysql57' && '5.7' || matrix.database == 'mysql80' && '8.0' || matrix.database == 'mysql' && '8.4' || matrix.database == 'mariadb' && '10.11' || 'sqlite' }}",
        'composer update phpunit/phpunit --with',
        'composer update johnpbloch/wordpress-core --with',
    ):
        assert expected_fact in workflow, f"Connector matrix assertion/setup missing: {expected_fact}"
    assert "Required MySQL process-concurrency gate" in workflow, "MySQL process gate missing"
    for variable in ("DB_CONNECTION", "DB_DATABASE"):
        declarations = [node for node in ET.parse(ROOT / "phpunit.xml").iter("env") if node.attrib.get("name") == variable]
        assert declarations, f"PHPUnit database default missing: {variable}"
        assert all(node.attrib.get("force", "false").lower() != "true" for node in declarations), f"PHPUnit must not override CI database: {variable}"

    assert re.search(r"DISPATCH_BASE.*inputs\.connector_release_base", workflow)
    assert "^[0-9a-fA-F]{40}$" in workflow

    connector = workflow.split("  wordpress:" + chr(10), 1)[1]
    artifact_build = connector.split("      - name: Resolve test tools for the customer PHP branch", 1)[0]
    assert "php-version: '8.5'" in artifact_build, "Connector release artifact must build on PHP 8.5"


def validate_sqlite_regression_gate(workflow):
    lines = workflow.splitlines()
    start = next((index for index, line in enumerate(lines) if line == "  sqlite_regressions:"), None)
    assert start is not None, "dedicated fast SQLite regression job missing"
    end = next((index for index in range(start + 1, len(lines)) if lines[index].startswith("  ") and not lines[index].startswith("    ") and lines[index].endswith(":")), len(lines))
    job = "\n".join(lines[start:end])
    assert "name: Server SQLite regression gate (PHP 8.5)" in job, "SQLite check must identify PHP 8.5"
    assert "php-version: '8.5'" in job, "SQLite regression gate must use PHP 8.5"
    assert re.search(r"(?m)^      DB_CONNECTION: sqlite$", job), "SQLite job must select the SQLite connection"
    assert re.search(r"(?m)^      DB_DATABASE: database/ci-sqlite-regressions\.sqlite$", job), "SQLite job must use its isolated disposable database file"
    assert re.search(r"(?m)^      CAREGRID_EXPECTED_DATABASE_DRIVER: sqlite$", job), "SQLite driver expectation missing"
    assert "scripts/tests/assert-ci-sqlite-driver.php" in job, "SQLite runtime engine assertion missing"
    assert "vendor/bin/phpunit" in job and "--fail-on-skipped" in job, "strict targeted PHPUnit regressions missing"
    for test_path in (
        "tests/Unit",
        "tests/Feature/AuthorizationMatrixTest.php",
        "tests/Feature/Account/AuthenticationTest.php",
        "tests/Feature/Account/AuthorizationTest.php",
        "tests/Feature/Account/CustomerAreaTest.php",
        "tests/Feature/Account/OnboardingTest.php",
        "tests/Feature/CustomerLocalizationTest.php",
        "tests/Feature/LocalizedMarketingRoutesTest.php",
    ):
        assert test_path in job, f"SQLite regression scope missing: {test_path}"
    assert "services:" not in job, "quick SQLite regressions must not start integration services"
    for forbidden in ("moto_server", "SFTP test service", "CAREGRID_TEST_REQUIRE_SERVICES"):
        assert forbidden not in job, f"quick SQLite job includes full integration service setup: {forbidden}"


# Temporary Composer audit ignores (option A, PR #594). Each entry is bound to one advisory ID, one locked
# package, the last affected version and a review-by date. Composer has no expiry for config.audit.ignore and
# the object form ("apply") is rejected by the pinned production build Composer 2.8.4, so this test is the
# expiry: after the review-by date, or once the package moves past the affected version, CI fails until the
# entry is removed (or re-reviewed). Removal path: GitHub issue linked from docs/PROJECT_STATUS.md.
TEMPORARY_AUDIT_IGNORES = {
    "PKSA-f7y1-63y2-26n7": {"package": "nesbot/carbon", "last_affected": "3.15.1", "review_by": "2027-01-31"},
    "PKSA-4m8w-st5d-6d84": {"package": "nesbot/carbon", "last_affected": "3.15.1", "review_by": "2027-01-31"},
    # guzzlehttp/guzzle 8.x: affected <8.6.4 (header continuation lines) and <8.6.1 (stream handler proxy credentials).
    "PKSA-3vmw-783p-b41f": {"package": "guzzlehttp/guzzle", "last_affected": "8.6.3", "review_by": "2027-01-31"},
    "PKSA-qbjw-g7cw-56zd": {"package": "guzzlehttp/guzzle", "last_affected": "8.6.0", "review_by": "2027-01-31"},
}
AUDIT_STEP = (
    "          composer audit --locked --no-interaction\n"
    "          composer audit --locked --no-interaction --working-dir=wordpress\n"
)


def _version_tuple(version):
    parts = version.lstrip("v").split(".")
    assert all(part.isdigit() for part in parts), f"unexpected version format: {version}"
    return tuple(int(part) for part in parts)


def validate_audit_ignores(root_manifest, wordpress_manifest, root_lock, workflow, today):
    """composer audit may only be relaxed by the exact, reviewed, unexpired entries above."""
    config = root_manifest.get("config") or {}
    assert "policy" not in config, "config.policy can relax advisories and changes the lock content-hash; review required"
    audit = config.get("audit") or {}
    assert set(audit) <= {"ignore"}, f"unexpected composer audit settings: {sorted(set(audit) - {'ignore'})}"
    ignore = audit.get("ignore") or {}
    assert isinstance(ignore, dict), "config.audit.ignore must map each advisory ID to its reason"
    unreviewed = set(ignore) - set(TEMPORARY_AUDIT_IGNORES)
    assert not unreviewed, f"config.audit.ignore names unreviewed advisory IDs: {sorted(unreviewed)}"
    locked = {package["name"]: package["version"] for package in root_lock.get("packages", []) + root_lock.get("packages-dev", [])}
    for advisory_id, reason in ignore.items():
        rule = TEMPORARY_AUDIT_IGNORES[advisory_id]
        assert isinstance(reason, str), f"{advisory_id}: the reason must be a string (Composer 2.8.4 schema)"
        assert reason.startswith(f"TEMPORARY, review-by {rule['review_by']}. {rule['package']} "), f"{advisory_id}: reason must start with the review-by marker"
        assert "docs/PROJECT_STATUS.md" in reason, f"{advisory_id}: reason must cite the exposure analysis"
        assert today <= rule["review_by"], f"{advisory_id}: temporary audit ignore expired on {rule['review_by']}; remove it or re-review"
        version = locked.get(rule["package"])
        assert version is not None, f"{advisory_id}: {rule['package']} is no longer locked; remove the ignore"
        assert _version_tuple(version) <= _version_tuple(rule["last_affected"]), (
            f"{advisory_id}: {rule['package']} {version} is past {rule['last_affected']}; remove the ignore"
        )
    wordpress_config = wordpress_manifest.get("config") or {}
    assert "audit" not in wordpress_config and "policy" not in wordpress_config, "wordpress/composer.json must not relax composer audit"
    assert AUDIT_STEP in workflow, "CI composer audit step must run unmodified in the root and wordpress/"


def expect_rejected(check, content, reason):
    try:
        check(content)
    except AssertionError:
        return
    raise AssertionError(f"policy accepted {reason}")


def main():
    for bad in ("uses: actions/checkout@v7", "uses: acme/action@main", "uses: acme/action@release"):
        expect_rejected(validate_action_refs, bad, "a mutable Action reference")
    validate_action_refs("uses: actions/checkout@" + "a" * 40 + " # v1\nuses: ./local-action")
    for bad in ("run: echo ${{ github.event.pull_request.title }}", "run: |\n  echo safe\n  echo ${{ github.event.inputs.value }}"):
        expect_rejected(validate_run_expressions, bad, "untrusted event context in shell")

    workflow = WORKFLOW.read_text(encoding="utf-8")
    validate_workflow_controls(workflow)
    validate_sqlite_regression_gate(workflow)
    mutations = (
        (workflow + "\npull_request_target:\n", "pull_request_target"),
        (workflow.replace("contents: read", "contents: write", 1), "write token permission"),
        (workflow.replace("name: Quality (lint, style, dependencies, build, secrets)", "name: quality removed", 1), "missing mandatory job"),
        (workflow.replace("Required MySQL process-concurrency gate", "optional MySQL process gate", 1), "missing MySQL process gate"),
        (workflow.replace("      mysql:\n        image: mysql:8.4", "      mysql:\n        image: mariadb:10.11", 1), "wrong Laravel engine"),
        (workflow.replace("CAREGRID_EXPECTED_DATABASE_VERSION=8.4", "CAREGRID_EXPECTED_DATABASE_VERSION=8.0", 1), "wrong MySQL version"),
        (workflow.replace("php: ['8.5']", "php: ['8.4']", 1), "server matrix must use PHP 8.5 only"),
        (workflow.replace("  sqlite_regressions:", "  quick_sqlite_missing:", 1), "missing dedicated SQLite regression gate"),
        (workflow.replace("^[0-9a-fA-F]{40}$", "^.+$", 1), "weak manual SHA grammar"),
    )
    for mutated, reason in mutations:
        expect_rejected(lambda content: (validate_workflow_controls(content), validate_sqlite_regression_gate(content)), mutated, reason)
    deployed = workflow + "\n      - name: forbidden\n        run: scripts/deploy-staging.sh\n"
    expect_rejected(lambda content: assert_no_deployment(content), deployed, "deployment command in CI")
    deployed_prod = workflow + "\n      - name: forbidden\n        run: python3 scripts/wpcaregrid-deploy-production-priv-2_1_6.py\n"
    expect_rejected(lambda content: assert_no_deployment(content), deployed_prod, "execution of production deploy helper")
    deployed_chained = workflow + "\n      - name: forbidden\n        run: python3 -m py_compile scripts/foo.py && deploy-production\n"
    expect_rejected(lambda content: assert_no_deployment(content), deployed_chained, "chained deployment command after compile")

    for path in sorted((ROOT / ".github/workflows").glob("*.y*ml")):
        content = path.read_text(encoding="utf-8")
        validate_action_refs(content, str(path))
        validate_run_expressions(content, str(path))
        if path.name == "weekly-dependency-release.yml":
            validate_weekly_deployment_workflow(content)
        else:
            assert_no_deployment(content)

    root_manifest = json.loads((ROOT / "composer.json").read_text(encoding="utf-8"))
    wordpress_manifest = json.loads((ROOT / "wordpress/composer.json").read_text(encoding="utf-8"))
    root_lock = json.loads((ROOT / "composer.lock").read_text(encoding="utf-8"))
    today = datetime.date.today().isoformat()
    validate_audit_ignores(root_manifest, wordpress_manifest, root_lock, workflow, today)

    if TEMPORARY_AUDIT_IGNORES:
        # Self-test on a fixture that carries every reviewed entry, so the checks stay meaningful after the
        # live composer.json drops an entry.
        def reason_for(advisory_id):
            rule = TEMPORARY_AUDIT_IGNORES[advisory_id]
            return f"TEMPORARY, review-by {rule['review_by']}. {rule['package']} (see docs/PROJECT_STATUS.md)"

        fixture = {"config": {"audit": {"ignore": {advisory_id: reason_for(advisory_id) for advisory_id in TEMPORARY_AUDIT_IGNORES}}}}
        # One locked version per package: the lowest last_affected, which every rule of that package accepts.
        fixture_versions = {}
        for rule in TEMPORARY_AUDIT_IGNORES.values():
            known = fixture_versions.get(rule["package"])
            if known is None or _version_tuple(rule["last_affected"]) < _version_tuple(known):
                fixture_versions[rule["package"]] = rule["last_affected"]
        fixture_lock = {"packages": [{"name": name, "version": version} for name, version in fixture_versions.items()]}
        first_id = next(iter(TEMPORARY_AUDIT_IGNORES))
        expired = (datetime.date.fromisoformat(min(r["review_by"] for r in TEMPORARY_AUDIT_IGNORES.values())) + datetime.timedelta(days=1)).isoformat()
        valid_day = min(r["review_by"] for r in TEMPORARY_AUDIT_IGNORES.values())
        clean_wordpress = {"config": {}}
        validate_audit_ignores(fixture, clean_wordpress, fixture_lock, workflow, valid_day)

        def with_ignore(change):
            manifest = copy.deepcopy(fixture)
            change(manifest["config"]["audit"]["ignore"])
            return manifest

        def with_config(**extra):
            manifest = copy.deepcopy(fixture)
            manifest["config"].update(extra)
            return manifest

        bumped_lock = copy.deepcopy(fixture_lock)
        for package in bumped_lock["packages"]:
            package["version"] += ".1"  # 3.15.1 -> 3.15.1.1: the smallest version past last_affected

        def lock_with(package_name, version):
            lock = copy.deepcopy(fixture_lock)
            for package in lock["packages"]:
                if package["name"] == package_name:
                    package["version"] = version
            return lock

        def check(manifest=fixture, wordpress=clean_wordpress, lock=fixture_lock, flow=workflow, day=valid_day):
            return lambda _content: validate_audit_ignores(manifest, wordpress, lock, flow, day)

        audit_mutations = (
            (check(manifest=with_ignore(lambda i: i.update({"PKSA-aaaa-bbbb-cccc": reason_for(first_id)}))), "an unreviewed advisory ID"),
            (check(manifest=with_ignore(lambda i: i.update({"CVE-2026-141398": reason_for(first_id)}))), "an alias ID outside the reviewed list"),
            (check(manifest=with_ignore(lambda i: i.update({"nesbot/carbon": reason_for(first_id)}))), "a package-wide ignore"),
            (check(manifest=with_ignore(lambda i: i.update({first_id: "fine"}))), "a reason without the review-by marker"),
            (check(manifest=with_ignore(lambda i: i.update({first_id: {"apply": "audit", "reason": reason_for(first_id)}}))), "an object reason (breaks Composer 2.8.4)"),
            (check(manifest=with_config(audit={"ignore": fixture["config"]["audit"]["ignore"], "ignore-severity": ["medium"]})), "a severity-wide ignore"),
            (check(manifest=with_config(policy={"advisories": {"audit": "report"}})), "config.policy relaxation"),
            (check(wordpress={"config": {"audit": {"ignore": [first_id]}}}), "an ignore in wordpress/composer.json"),
            (check(day=expired), "an expired review-by date"),
            (check(lock=bumped_lock), "an ignore kept after a fixed version is locked"),
            (check(lock={"packages": []}), "an ignore kept after the package is removed"),
            *(
                [(check(lock=lock_with("guzzlehttp/guzzle", "8.6.4")), "guzzle at the fixed 8.6.4 with the ignores still present"),
                 (check(lock=lock_with("guzzlehttp/guzzle", "8.6.1")), "guzzle at 8.6.1 with the proxy-credential ignore still present")]
                if "guzzlehttp/guzzle" in fixture_versions else []
            ),
            (check(flow=workflow.replace("composer audit --locked --no-interaction\n", "composer audit --locked --no-interaction || true\n", 1)), "a non-failing CI audit step"),
        )
        for rejected_check, reason in audit_mutations:
            expect_rejected(rejected_check, None, reason)

    composer_files = (ROOT / "composer.json", ROOT / "wordpress/composer.json")
    lock_files = (ROOT / "composer.lock", ROOT / "wordpress/composer.lock")
    for path in composer_files:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        assert not manifest.get("repositories"), f"custom Composer repositories require review: {path}"
    for path in lock_files:
        lock = json.loads(path.read_text(encoding="utf-8"))
        for package in lock.get("packages", []) + lock.get("packages-dev", []):
            for field in ("dist", "source"):
                url = (package.get(field) or {}).get("url")
                if url:
                    assert url.startswith("https://"), f"non-HTTPS Composer source requires review: {package.get('name')}"
    lock = json.loads((ROOT / "package-lock.json").read_text(encoding="utf-8"))
    for name, package in lock.get("packages", {}).items():
        resolved = package.get("resolved")
        if resolved:
            assert resolved.startswith("https://registry.npmjs.org/"), f"non-registry npm source requires review: {name}"


if __name__ == "__main__":
    main()
