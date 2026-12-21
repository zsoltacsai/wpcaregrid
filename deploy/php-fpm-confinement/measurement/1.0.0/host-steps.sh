#!/bin/bash
# Phase 3 of docs/PRODUCTION_HELPER_2_1_43_DESIGN.md on the production host. Run as root, one step per boot:
#   prepare   on -44: backups fresh, jobs fence closed, tool preconditions met, one-shot boot into -48, REBOOT
#   measure   on -48: measurement; REBOOT back to the saved default (-44) only after a restored PASS
#   finish    on -44: open the fence, check the site and the jobs
# Every stop before a reboot is safe for the site. `prepare` opens the fence again when it stops; `measure` leaves the
# host on -48 with the site up and the fence closed (also if it is killed; the operator watches, heartbeats alert); exit 3 of the tool means the site is NOT proven restored.
set -uo pipefail
export SYSTEMD_PAGER='' PAGER=cat LC_ALL=C.UTF-8
STEP=${1:?prepare|measure|finish}
OLD=7.0.0-44-generic NEW=7.0.0-48-generic
MENU='Advanced options for Ubuntu>Ubuntu, with Linux'
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=/root/wpcg-measurement-48
COPY=/home/deploy/.private/wpcg-measurement-48.tgz
PACKED=0
JOBS=/usr/local/sbin/wpcaregrid-production-jobs
UNDO=0
die() { echo "STOP: $*"; exit 1; }
undo_prepare() {  # every end of `prepare` except the reboot itself, also a lost connection
    [ "$UNDO" = 1 ] || return 0
    UNDO=0
    grub-editenv - unset next_entry
    "$JOBS" open 2>&1 | tail -5
}
trap undo_prepare EXIT
if [ "$STEP" = measure ]; then trap : HUP INT TERM; else trap 'exit 1' HUP INT TERM; fi  # a measurement is always seen through
site() { curl -sk -o /dev/null -w '%{http_code}' --max-time 15 --resolve wpcaregrid.com:443:127.0.0.1 "https://wpcaregrid.com$1"; }
site_ok() {
    local page
    for page in /up /login /hu /en; do
        for _ in 1 2 3 4 5 6 7 8 9 10 11 12; do [ "$(site "$page")" = 200 ] && break; sleep 5; done
        [ "$(site "$page")" = 200 ] || { echo "$page $(site "$page")"; return 1; }
    done
}
kernel() { [ "$(uname -r)" = "$1" ] || die "running kernel is $(uname -r), expected $1"; }
default_is_old() { grub-editenv list | grep -qx "saved_entry=$MENU $OLD"; }
close_fence() {
    for _ in 1 2 3 4 5; do
        systemctl reset-failed wpcaregrid-production-scheduler.service 2>/dev/null
        "$JOBS" close >/dev/null 2>&1 && return 0
        sleep 5
    done
    return 1
}
quiet_apt() { systemctl stop apt-daily.timer apt-daily-upgrade.timer; ! fuser -s /var/lib/dpkg/lock-frontend; }
client_options() {  # read by mysql through a pipe, so the password never reaches a file or an argument
    python3 -I - <<'PY'
import json
c = json.load(open('/etc/wpcaregrid-deploy/credentials/production-database-2.0.0.json'))['target']
print('[client]\nuser="%s"\npassword="%s"\nsocket=/run/mysqld/wpcaregrid-production.sock' % (c['username'], c['password']))
PY
}
fresh_platform_backup() {
    local db
    db=$(sed -n 's/^DB_DATABASE=//p' /var/lib/wpcaregrid-deploy/production/shared/.env | tr -d '"')
    [[ $db =~ ^[A-Za-z0-9_]+$ ]] || return 1
    mysql --defaults-extra-file=<(client_options) -N -e "SELECT CONCAT('platform backup verified ', MAX(verified_at)) FROM platform_database_backups WHERE status='verified' HAVING MAX(verified_at) > UTC_TIMESTAMP() - INTERVAL 26 HOUR" "$db" | grep 'platform backup verified'
}
pack_evidence() {  # root keeps the original; the copy is written by deploy itself, so no link of theirs is followed as root
    local sum
    rm -f "$OUT.tgz"
    (umask 077 && tar -C /root -czf "$OUT.tgz" "$(basename "$OUT")") && gzip -t "$OUT.tgz" || return 1
    # shellcheck disable=SC2016
    runuser -u deploy -- bash -c 'umask 077; rm -f -- "$1" && cat > "$1"' _ "$COPY" < "$OUT.tgz" || return 1
    sum=$(sha256sum < "$OUT.tgz")
    [ "$sum" = "$(runuser -u deploy -- cat "$COPY" | sha256sum)" ] || return 1
    echo "evidence archive ${sum%% *}" || true
}

date -u +%FT%TZ
[ "$EUID" = 0 ] || die 'root required'
(cd "$HERE" && sha256sum -c SHA256SUMS) || die 'tool files differ'
case "$STEP" in
prepare)
    kernel $OLD
    default_is_old || die 'saved GRUB default is not the old kernel'
    grep -q "menuentry 'Ubuntu, with Linux $NEW'" /boot/grub/grub.cfg || die 'no menu entry for the new kernel'
    [ -s "/boot/vmlinuz-$NEW" ] && [ -s "/boot/initrd.img-$NEW" ] || die 'new kernel files missing'
    [ -e "$OUT" ] && die "$OUT exists"
    fresh_platform_backup || die 'no verified platform backup from the last 26 hours'
    site_ok || die 'site is not healthy before the start'
    quiet_apt || die 'a package manager is running'
    UNDO=1
    close_fence || die 'jobs fence did not close'
    "$JOBS" status
    python3 -I -B "$HERE/measure.py" check --kernel $OLD || die 'preconditions not met'
    grub-reboot "$MENU $NEW" && grub-editenv list | grep -qx "next_entry=$MENU $NEW" || die 'one-shot boot entry not set'
    default_is_old || die 'saved default changed'
    echo 'PREPARED: rebooting'; sync
    systemctl reboot && UNDO=0 ;;
measure)
    kernel $NEW
    default_is_old || die 'saved GRUB default is not the old kernel'
    grub-editenv list | grep '^next_entry=.' && die 'one-shot entry was not consumed'
    site_ok || die 'site is not healthy on the new kernel'
    quiet_apt || die 'a package manager is running'
    close_fence || die 'jobs fence is not closed'
    python3 -I -B "$HERE/measure.py" run --kernel $NEW --output "$OUT"
    rc=$?
    echo "measure rc=$rc"
    if [ -d "$OUT" ]; then
        cat "$OUT/summary.json" "$OUT/host-identity.json"
        pack_evidence && PACKED=1
    fi
    [ $rc = 3 ] && { echo 'RESTORE INCOMPLETE: not rebooting'; python3 -I -B "$HERE/measure.py" status; exit 3; }
    site_ok || die 'site is not healthy after the measurement'
    [ $rc = 0 ] || die 'no PASS; the host stays on the new kernel for diagnosis'
    [ "$PACKED" = 1 ] || die 'evidence was not packed; not rebooting'
    echo 'MEASURED: rebooting'; sync
    systemctl reboot ;;
finish)
    kernel $OLD
    python3 -I -B "$HERE/measure.py" status
    site_ok || die 'site is not healthy; the fence stays closed'
    "$JOBS" open || die 'jobs fence did not open'
    sleep 8
    "$JOBS" status
    supervisorctl status | grep wpcaregrid-production
    grub-editenv list
    readlink /var/www/wpcaregrid-production/current
    systemctl --failed --no-legend
    site_ok && echo FINISHED ;;
*) die 'unknown step' ;;
esac
