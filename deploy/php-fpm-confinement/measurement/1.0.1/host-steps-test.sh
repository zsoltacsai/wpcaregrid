#!/bin/bash
# Runs host-steps.sh in a temporary directory with stubbed commands and compares the end state of every path. No root, no host access.
# Each case: name, step, expected "fence/one-shot entry/finish unit/reboot/system timers", expected text.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
B=$(mktemp -d) && cd "$B" || exit 1
trap 'rm -rf "$B"' EXIT
mkdir tool bin root units boot grub home s
sed -e "s#/root/#$B/root/#g; s#-C /root#-C $B/root#; s#/home/deploy/.private#$B/home#; s#/usr/local/sbin/wpcaregrid-production-jobs#$B/bin/jobs#; s#/etc/systemd/system/#$B/units/#; s#/boot/grub/grub.cfg#$B/grub/grub.cfg#; s#\"/boot/#\"$B/boot/#g; s#/var/lib/wpcaregrid-deploy/production/shared/.env#$B/env#; s#/var/lib/wpcaregrid-deploy/production/state/#$B/s/#; s#/var/www/wpcaregrid-production/current#$B/current#; s#sleep [0-9]*#sleep 0#g; s#python3 -I -B#$B/bin/py#g; s#<(client_options)#/dev/null#; s#\[ \"\$EUID\" = 0 \]#true#" "$HERE/host-steps.sh" > tool/host-steps.sh
touch tool/measure.py; (cd tool && sha256sum host-steps.sh measure.py > SHA256SUMS)
echo 'DB_DATABASE="wpcg"' > env; ln -s rel current
OLD=7.0.0-48-generic NEW=7.0.0-56-generic
stub() { printf '#!/bin/bash\nS=%s\n%s\n' "$B/s" "$2" > "bin/$1"; chmod +x "bin/$1"; }
stub uname 'cat $S/kernel'
stub curl 'printf %s "$(cat $S/http)"'
stub fuser '[ -e $S/aptbusy ]'
stub apt-mark 'case $1 in hold) [ -e $S/nohold ] && exit 1; shift; printf "%s\n" "$@" > $S/hold ;; showhold) cat $S/hold ;; esac'
stub grub-editenv 'if [ "$1" = list ]; then cat $S/grubenv; else grep -v ^next_entry= $S/grubenv > $S/g; mv $S/g $S/grubenv; fi'
stub grub-reboot 'echo "next_entry=$1" >> $S/grubenv'
stub systemctl 'case "$1 ${2:-}" in reboot*) [ -e $S/refuse ] && exit 1; touch $S/rebooted ;; is-enabled*) echo enabled ;; "show -p") case "$*" in *"ActiveState --value certbot.service") [ -e $S/certbot ] && echo activating || echo inactive ;; *ActiveState*) echo inactive ;; *) printf "apt-daily.service\n\ncertbot.service\n" ;; esac ;; "is-active certbot.service") exit 3 ;; list-units*) [ -e $S/notimers ] || printf "%s loaded active waiting x\n" apt-daily.timer certbot.timer wpcaregrid-production-scheduler.timer ;; *wpcaregrid-production-scheduler.timer*) exit 9 ;; "stop apt-daily.timer") [ "$*" = "stop apt-daily.timer certbot.timer cron.service" ] && echo off > $S/apt ;; "start apt-daily.timer") [ "$*" = "start apt-daily.timer certbot.timer cron.service" ] && echo on > $S/apt ;; esac; exit 0'
stub jobs 'case $1 in close) touch $S/workers-disabled ;; open) rm -f $S/workers-disabled ;; esac; exit 0'
stub mysql '[ -e $S/dbfail ] && exit 1
case "$*" in *"FROM jobs"*) cat $S/busy ;; *) [ -e $S/stale ] || echo "platform backup data of x" ;; esac'
stub py 'case $2 in check) [ ! -e $S/checkfail ] ;; run) mkdir -p "$6"; echo {} > "$6/summary.json"; echo {} > "$6/host-identity.json"; [ -e $S/killed ] && { touch ROOT/wpcg-measurement-state.json; echo 503 > $S/http; }; exit $(cat $S/rc) ;;
restore) [ -e $S/restorefail ] && exit 3; rm -f ROOT/wpcg-measurement-state.json; echo 200 > $S/http ;; esac'
sed -i "s#ROOT/#$B/root/#g" bin/py
stub runuser 'shift 3; exec "$@"'
stub supervisorctl 'echo x wpcaregrid-production RUNNING'
FAILED=0 N=0
run() {  # name step kernel fence expected text [state files: name or name=value]
    local name=$1 step=$2 kernel=$3 fence=$4 want=$5 text=$6 out got f; shift 6
    rm -rf s/* units/* root/* home/* boot/* grub/*; N=$((N + 1))
    for k in $OLD $NEW; do echo x > boot/vmlinuz-$k; echo x > boot/initrd.img-$k; echo "menuentry 'Ubuntu, with Linux $k' {" >> grub/grub.cfg; done
    echo 200 > s/http; echo 0 > s/busy; echo 0 > s/rc; echo on > s/apt; : > s/hold; echo "$kernel" > s/kernel
    echo "saved_entry=Advanced options for Ubuntu>Ubuntu, with Linux $OLD" > s/grubenv
    [ "$fence" = closed ] && touch s/workers-disabled
    for f in "$@"; do case $f in STATE) touch root/wpcg-measurement-state.json ;; NO_OLD) rm boot/vmlinuz-$OLD ;; OLD_DEFAULT_LOST) sed -i "s/$OLD/$NEW/" s/grubenv ;; ENTRY_LEFT) echo "next_entry=Advanced options for Ubuntu>Ubuntu, with Linux $NEW" >> s/grubenv ;; *=*) echo "${f#*=}" > "s/${f%%=*}" ;; *) touch "s/$f" ;; esac; done
    out=$(PATH="$B/bin:$PATH" bash tool/host-steps.sh "$step" 2>&1)
    got="$([ -e s/workers-disabled ] && echo closed || echo open)/$(grep -cxF "next_entry=Advanced options for Ubuntu>Ubuntu, with Linux $NEW" s/grubenv)/$(ls units | wc -l)/$([ -e s/rebooted ] && echo reboot || echo stay)/$(cat s/apt)"
    if [ "$got" = "$want" ] && grep -qF -- "$text" <<< "$out"; then echo "ok   $name"; else echo "FAIL $name: $got, expected $want, text '$text'"; tail -4 <<< "$out"; FAILED=1; fi
}
STOP=open/0/0/stay/on
run 'prepare' prepare $OLD open closed/1/0/reboot/off PREPARED
run 'prepare, wrong kernel' prepare $NEW open $STOP 'running kernel is'
run 'prepare, other default' prepare $OLD open $STOP 'saved GRUB default' OLD_DEFAULT_LOST
run 'prepare, database fails' prepare $OLD open $STOP 'no verified platform backup' dbfail
run 'prepare, old backup' prepare $OLD open $STOP 'no verified platform backup' stale
run 'prepare, backup running' prepare $OLD open $STOP 'a backup is running' busy=1
run 'prepare, apt running' prepare $OLD open $STOP 'package manager' aptbusy
run 'prepare, timers unreadable' prepare $OLD open $STOP 'timers cannot be read' notimers
run 'prepare, timer job running' prepare $OLD open $STOP 'certbot.service is still running' certbot
run 'prepare, no hold' prepare $OLD open $STOP 'not on hold' nohold
run 'prepare, old kernel gone' prepare $OLD open $STOP 'old kernel is not bootable' NO_OLD
run 'prepare, unfinished measurement' prepare $OLD open $STOP 'unfinished' STATE
run 'prepare, preconditions' prepare $OLD open $STOP 'preconditions' checkfail
run 'prepare, reboot refused' prepare $OLD open $STOP PREPARED refuse
run 'measure' measure $NEW closed closed/0/1/reboot/off MEASURED
run 'measure, wrong kernel' measure $OLD closed closed/0/0/stay/on 'JOBS FENCE IS CLOSED'
run 'measure, unfinished measurement' measure $NEW closed closed/0/0/stay/on 'JOBS FENCE IS CLOSED' STATE
run 'measure, other default' measure $NEW closed $STOP 'saved GRUB default' OLD_DEFAULT_LOST
run 'measure, entry left' measure $NEW closed $STOP 'not consumed' ENTRY_LEFT
run 'measure, database fails' measure $NEW closed $STOP 'no verified platform backup' dbfail
run 'measure, old backup' measure $NEW closed $STOP 'no verified platform backup' stale
run 'measure, backup row' measure $NEW closed $STOP 'a backup is running' busy=1
run 'measure, apt running' measure $NEW closed $STOP 'package manager' aptbusy
run 'measure, site down' measure $NEW closed $STOP 'not healthy' http=500
run 'measure, no result' measure $NEW closed $STOP 'no PASS' rc=1
run 'measure, refused' measure $NEW closed $STOP 'no PASS' rc=2
run 'measure, second restore' measure $NEW closed $STOP 'second restore succeeded' rc=3
for rc in 130 137; do
    run "measure, killed ($rc), restored" measure $NEW closed $STOP 'second restore succeeded' rc=$rc killed
    run "measure, killed ($rc), restore fails" measure $NEW closed closed/0/0/stay/off 'JOBS FENCE IS CLOSED' rc=$rc killed restorefail
done
run 'measure, restore fails' measure $NEW closed closed/0/0/stay/off 'systemctl start apt-daily.timer certbot.timer cron.service' rc=3 restorefail
run 'measure, old kernel gone' measure $NEW closed $STOP 'no longer bootable' NO_OLD
run 'measure, reboot refused' measure $NEW closed $STOP MEASURED refuse
run 'finish' finish $OLD closed open/0/0/stay/on FINISHED
run 'finish, wrong kernel' finish $NEW closed closed/0/0/stay/on 'JOBS FENCE IS CLOSED'
run 'finish, site down' finish $OLD closed closed/0/0/stay/on 'JOBS FENCE IS CLOSED' http=500
run 'finish, unfinished measurement' finish $OLD closed closed/0/0/stay/on 'JOBS FENCE IS CLOSED' STATE
[ $FAILED = 0 ] && echo "PASS $N cases" || { echo FAILED; exit 1; }
