#!/bin/bash
# Measurement phase of docs/PRODUCTION_HELPER_2_1_44_DESIGN.md on the production host. Run as root, one step per boot:
# (1.0.0 with the kernels -48 and -56, the data time of the platform backup, and a stop while a backup job runs)
#   prepare   on -48: backups fresh, jobs fence closed, tool preconditions met, one-shot boot into -56, REBOOT
#   measure   on -56: measurement; REBOOT back to the saved default (-48) only after a restored PASS
#   finish    on -48: open the fence, check the site and the jobs; `measure` installs it as a unit that runs once after
#             the reboot and removes itself, output in /run/wpcg-measurement-finish.log
# `prepare` and `measure` open the fence and start the system timers again when they stop without a reboot; after a failed
# `measure` the host stays on -56 with the site and the jobs running, and `measure` can be repeated. The fence stays closed
# only after: a start on the wrong kernel or with an unfinished measurement, a restore that failed twice, a `finish` that
# stops, a SIGKILL or a power loss. The script then says so, except after the last two; the operator watches and the heartbeats alert.
# `prepare` puts the packages of the old kernel on hold: it is the only kernel that can release until the switch.
set -uo pipefail
export SYSTEMD_PAGER='' PAGER=cat LC_ALL=C.UTF-8
STEP=${1:?prepare|measure|finish}
OLD=7.0.0-48-generic NEW=7.0.0-56-generic
MENU='Advanced options for Ubuntu>Ubuntu, with Linux'
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=/root/wpcg-measurement-$(date -u +%Y%m%dT%H%M%SZ)
COPY=/home/deploy/.private/wpcg-measurement-56.tgz
PACKED=0 TIMERS=''
JOBS=/usr/local/sbin/wpcaregrid-production-jobs
UNDO=0 REBOOTING=0
STATE=/root/wpcg-measurement-state.json  # measure.py keeps it while `current` may still point to the fixture release
CLOSED=/var/lib/wpcaregrid-deploy/production/state/workers-disabled
FINISH=/etc/systemd/system/wpcg-measurement-finish.service
die() { echo "STOP: $*"; exit 1; }
remove_finish() {
    [ -e "$FINISH" ] || return 0
    systemctl disable wpcg-measurement-finish.service 2>/dev/null
    rm -f "$FINISH"
    systemctl daemon-reload
}
install_finish() {
    cat > "$FINISH" <<UNIT || return 1
[Unit]
Description=WP CareGrid: open the jobs fence after the confinement measurement (once)
Wants=network-online.target
After=network-online.target nginx.service wpcaregrid-production-php8.5-fpm.service mysql@wpcaregrid-production.service supervisor.service wpcaregrid-production-workers.service
[Service]
Type=oneshot
ExecStart=/bin/bash $HERE/host-steps.sh finish
StandardOutput=file:/run/wpcg-measurement-finish.log
StandardError=inherit
TimeoutStartSec=900
[Install]
WantedBy=multi-user.target
UNIT
    chmod 0644 "$FINISH" && systemctl daemon-reload && systemctl enable wpcg-measurement-finish.service \
        && [ "$(systemctl is-enabled wpcg-measurement-finish.service)" = enabled ]
}
undo() {  # every end of a step except the reboot itself, also a lost connection
    if [ "$UNDO" != 1 ] || [ -e "$STATE" ]; then  # with a state file `current` may be the fixture: nothing may start
        [ "$REBOOTING" = 1 ] || [ -z "$TIMERS" ] || echo "STOPPED UNITS: after the repair, systemctl start" $TIMERS "(a reboot starts them too)"
        [ "$REBOOTING" = 1 ] || [ ! -e "$CLOSED" ] || echo "JOBS FENCE IS CLOSED: repair first (measure.py restore if $STATE exists), then: $JOBS open"
        return 0
    fi
    UNDO=0
    grub-editenv - unset next_entry
    remove_finish
    start_timers
    "$JOBS" open 2>&1 | tail -5
}
trap undo EXIT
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
start_timers() { [ -z "$TIMERS" ] || systemctl start $TIMERS; TIMERS=''; }  # names without spaces, one word each
timer_work_done() {  # stopping a timer does not stop what it has already started
    local unit
    for unit in $(systemctl show -p Unit --value $(grep '\.timer$' <<< "$TIMERS")); do
        for _ in {1..24}; do  # not is-active: it exits with 3 for a oneshot job that is running
            case $(systemctl show -p ActiveState --value "$unit") in
                inactive|failed) continue 2 ;;
                *) sleep 5 ;;
            esac
        done
        echo "$unit is still running"; return 1
    done
}
quiet_host() {  # apt, certbot, cron and every other system timer: a new process changes /proc, and the collector compares it
    TIMERS=$(systemctl list-units --type=timer --state=active --plain --no-legend | awk '$1 !~ /^wpc/ {print $1}')
    grep -qx apt-daily.timer <<< "$TIMERS" || return 1
    systemctl is-active --quiet cron.service && TIMERS+=$'\ncron.service'
    systemctl stop $TIMERS
    ! fuser -s /var/lib/dpkg/lock-frontend && timer_work_done || { start_timers; return 1; }
}
bootable() { [ -s "/boot/vmlinuz-$1" ] && [ -s "/boot/initrd.img-$1" ] && grep -q "menuentry 'Ubuntu, with Linux $1'" /boot/grub/grub.cfg; }
hold_old() { apt-mark hold "linux-image-$OLD" "linux-modules-$OLD" && [ "$(apt-mark showhold "linux-image-$OLD" "linux-modules-$OLD" | wc -l)" = 2 ]; }
client_options() {  # read by mysql through a pipe, so the password never reaches a file or an argument
    python3 -I - <<'PY'
import json
c = json.load(open('/etc/wpcaregrid-deploy/credentials/production-database-2.0.0.json'))['target']
print('[client]\nuser="%s"\npassword="%s"\nsocket=/run/mysqld/wpcaregrid-production.sock' % (c['username'], c['password']))
PY
}
query() {
    local db
    db=$(sed -n 's/^DB_DATABASE=//p' /var/lib/wpcaregrid-deploy/production/shared/.env | tr -d '"')
    [[ $db =~ ^[A-Za-z0-9_]+$ ]] || return 1
    mysql --defaults-extra-file=<(client_options) -N -e "SET time_zone='+00:00'; $1" "$db"
}
fresh_platform_backup() {  # the age of the data, not of the last verification
    query "SELECT CONCAT('platform backup data of ', MAX(created_for_backup_at)) FROM platform_database_backups WHERE status='verified' AND verified_at IS NOT NULL HAVING MAX(created_for_backup_at) > UTC_TIMESTAMP() - INTERVAL 26 HOUR" | grep 'platform backup data of'
}
no_backup_running() {  # customer backups (queue and site) and a platform backup; rows older than the limits are leftovers
    [ "$(query "SELECT (SELECT COUNT(*) FROM jobs WHERE queue='backups' AND reserved_at IS NOT NULL)
        + (SELECT COUNT(*) FROM backups WHERE status IN ('running','uploading','uploaded','verifying') AND updated_at > UTC_TIMESTAMP() - INTERVAL 6 HOUR)
        + (SELECT COUNT(*) FROM platform_database_backups WHERE status IN ('creating','stored') AND created_at > UTC_TIMESTAMP() - INTERVAL 2 HOUR)")" = 0 ]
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
    [ ! -e "$STATE" ] || die 'an unfinished measurement is on the host; measure.py restore first'
    default_is_old || die 'saved GRUB default is not the old kernel'
    bootable $NEW || die 'the new kernel is not bootable'
    bootable $OLD || die 'the old kernel is not bootable'
    fresh_platform_backup || die 'no verified platform backup with data from the last 26 hours'
    no_backup_running || die 'a backup is running, or the tables cannot be read'
    site_ok || die 'site is not healthy before the start'
    UNDO=1
    quiet_host || die 'a package manager or a timer job is running, or the timers cannot be read'
    hold_old || die 'the packages of the old kernel are not on hold'
    close_fence || die 'jobs fence did not close'
    "$JOBS" status
    python3 -I -B "$HERE/measure.py" check --kernel $OLD || die 'preconditions not met'
    grub-reboot "$MENU $NEW" && grub-editenv list | grep -qx "next_entry=$MENU $NEW" || die 'one-shot boot entry not set'
    default_is_old || die 'saved default changed'
    echo 'PREPARED: rebooting'; sync
    systemctl reboot && UNDO=0 REBOOTING=1 ;;
measure)
    kernel $NEW
    [ ! -e "$STATE" ] || die 'an unfinished measurement is on the host; measure.py restore first, the fence stays as it is'
    UNDO=1  # the fence is still closed from `prepare`; every stop from here on opens it
    default_is_old || die 'saved GRUB default is not the old kernel'
    grub-editenv list | grep '^next_entry=.' && die 'one-shot entry was not consumed'
    site_ok || die 'site is not healthy on the new kernel'
    quiet_host || die 'a package manager or a timer job is running, or the timers cannot be read'
    fresh_platform_backup || die 'no verified platform backup with data from the last 26 hours'
    no_backup_running || die 'a backup is running, or the tables cannot be read'
    close_fence || die 'jobs fence did not close'
    setsid --wait python3 -I -B "$HERE/measure.py" run --kernel $NEW --output "$OUT"  # own session: Ctrl-C or a lost terminal does not reach it
    rc=$?
    echo "measure rc=$rc"
    if [ -d "$OUT" ]; then
        cat "$OUT/summary.json" "$OUT/host-identity.json"
        pack_evidence && PACKED=1
    fi
    if [ $rc = 3 ] || [ -e "$STATE" ]; then  # the restore was incomplete or never ran (killed): once more, then either a normal failure or a clear stop
        sleep 10
        if python3 -I -B "$HERE/measure.py" restore && [ ! -e "$STATE" ] && site_ok; then
            systemctl stop wpcg-measurement-guard.timer
            die 'no result; the second restore succeeded, the jobs are opened again'
        fi
        UNDO=0
        python3 -I -B "$HERE/measure.py" status
        die 'RESTORE INCOMPLETE: guard armed, jobs fence closed, not rebooting; repair, then measure.py restore and jobs open'
    fi
    site_ok || die 'site is not healthy after the measurement'
    [ $rc = 0 ] || die 'no PASS; the host stays on the new kernel for diagnosis'
    [ "$PACKED" = 1 ] || die 'evidence was not packed; not rebooting'
    bootable $OLD || die 'the old kernel is no longer bootable; not rebooting'
    install_finish || die 'the finish unit could not be installed; not rebooting'
    echo 'MEASURED: rebooting'; sync
    systemctl reboot && UNDO=0 REBOOTING=1 ;;
finish)
    remove_finish  # first, so that no later boot can run it again
    kernel $OLD
    python3 -I -B "$HERE/measure.py" status
    [ ! -e "$STATE" ] || die 'an unfinished measurement is on the host; measure.py restore first, the fence stays closed'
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
