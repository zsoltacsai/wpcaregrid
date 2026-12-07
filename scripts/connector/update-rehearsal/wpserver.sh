#!/usr/bin/env bash
# stop|start the throw-away WordPress web server (used to make core's post-update loopback check fail).
R="${REHEARSAL_DIR:?set REHEARSAL_DIR}"; . "$R/env.sh"
case "${1:-}" in
  stop) pkill -P "$(cat "$R/wpserver.pid")" 2>/dev/null; kill "$(cat "$R/wpserver.pid")" 2>/dev/null; sleep 1;;
  start) REHEARSAL_WP_DIR="$R/wp" PHP_CLI_SERVER_WORKERS=4 setsid nohup php -S 127.0.0.1:8319 -t "$REPO/wordpress/vendor/johnpbloch/wordpress-core" "$HERE/wp-router.php" > "$R/wpserver.log" 2>&1 < /dev/null &
         echo $! > "$R/wpserver.pid"; sleep 1;;
  *) echo "usage: wpserver.sh stop|start" >&2; exit 2;;
esac
