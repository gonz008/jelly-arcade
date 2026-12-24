#!/bin/bash
# Installs or updates the arcade. Run it on the server, from this folder. Safe to run again:
# it never deletes games, never replaces your .env, and backs up the scores before an update.
#   ARCADE_NAME="Our Arcade" TZ=America/New_York ./install.sh      (both are only used the first time)
set -euo pipefail
cd "$(dirname "$0")"
C=arcade-manager
say() { echo "== $*"; }
die() { echo "STOPPED: $*" >&2; exit 1; }
val() { local v; v=$(grep -E "^$1=" .env | tail -1 | cut -d= -f2- || true); echo "${v:-$2}"; }
running() { [ "$(docker inspect -f '{{.State.Running}}' $C 2>/dev/null)" = true ]; }

say "Checking the server"
command -v docker >/dev/null || die "Docker isn't available here."
docker info >/dev/null 2>&1 || die "Docker isn't running, or this user can't use it."
docker compose version >/dev/null 2>&1 || die "Docker Compose is missing. On Unraid, install the Compose Manager plugin from the Apps tab."

if [ ! -f .env ]; then
  cp .env.example .env
  [ -z "${ARCADE_NAME:-}" ] || sed -i "s|^ARCADE_NAME=.*|ARCADE_NAME=${ARCADE_NAME//|/}|" .env
  [ -z "${TZ:-}" ] || sed -i "s|^TZ=.*|TZ=$TZ|" .env
  echo "ARCADE_IMAGE=jelly-arcade:local" >> .env
  say "Made .env with your settings"
fi
unset ARCADE_NAME TZ ARCADE_IMAGE GAMES_DIR DATA_DIR PUID PGID     # from here on .env decides
GAMES=$(val GAMES_DIR /mnt/user/games/html); DATA=$(val DATA_DIR /mnt/cache/appdata/arcade-manager)
OWNER=$(val PUID 99):$(val PGID 100); IMAGE=$(val ARCADE_IMAGE ghcr.io/gonz008/jelly-arcade:latest)

# On Unraid, writing under /mnt when nothing is mounted there fills memory and is lost on reboot.
for d in "$GAMES" "$DATA"; do
  p=$d; while [ ! -d "$p" ]; do p=$(dirname "$p"); done
  case $d in /mnt/*) [ "$(df -P "$p" | awk 'NR==2{print $6}')" != / ] || die "$d isn't on a mounted disk. Is the array started, and is the cache pool really called that? Fix the path in .env.";; esac
done
case $DATA in /mnt/user/*) die "DATA_DIR must be a direct pool path such as /mnt/cache/appdata/arcade-manager. Databases can break under /mnt/user.";; esac
free=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo); [ "$free" -ge 400 ] || die "Only $free MB of memory is free. The arcade can use up to 256 MB."
if ! running; then
  for port in 8585 8586; do
    if (exec 3<>/dev/tcp/127.0.0.1/$port) 2>/dev/null; then die "Something else already uses port $port: $(docker ps --filter publish=$port --format '{{.Names}}')"; fi
  done
fi
echo "   memory free: $free MB"

say "Preparing folders"
first=; [ -f "$DATA/arcade.db" ] || first=1
[ -d "$GAMES" ] || { mkdir -p "$GAMES"; chown "$OWNER" "$GAMES"; echo "   made $GAMES"; }
mkdir -p "$DATA"; chown -R "$OWNER" "$DATA"
if [ -n "$first" ]; then
  for g in starter-games/*/; do
    n=$(basename "$g")
    if [ -e "$GAMES/$n" ]; then echo "   kept your own $n"; else cp -R "$g" "$GAMES/$n"; chown -R "$OWNER" "$GAMES/$n"; echo "   added $n"; fi
  done
elif running; then
  docker exec $C python -c "import sqlite3,time;a=sqlite3.connect('/data/arcade.db');b=sqlite3.connect(time.strftime('/data/before-update-%Y%m%d-%H%M%S.db'));a.backup(b)"
  echo "   scores and settings backed up"
fi

say "Getting the image"
# Keep the working version under its own name first: Docker can drop it as soon as a new one is built.
old=; if running && docker tag "$(docker inspect -f '{{.Image}}' $C)" jelly-arcade:rollback; then old=1; fi
case $IMAGE in */*) docker compose pull -q;; *) docker build -q -t "$IMAGE" . >/dev/null;; esac

start() {
  docker compose up -d --force-recreate >/dev/null 2>&1 || return 1
  for _ in $(seq 100); do [ "$(docker inspect -f '{{.State.Health.Status}}' $C 2>/dev/null)" = healthy ] && return 0
    [ "$(docker inspect -f '{{.RestartCount}}' $C 2>/dev/null || echo 0)" -lt 4 ] || return 1     # it keeps crashing
    sleep 1; done
  return 1
}
say "Starting"
if ! start; then
  docker logs --tail 40 $C >&2 || true
  if [ -n "$old" ]; then
    if ARCADE_IMAGE=jelly-arcade:rollback start; then die "The new version didn't start, so the previous one is running again."; fi
  fi
  die "The arcade didn't start. The messages above say why."
fi

say "Checking what is really running"
ok() { echo "   ok: $1"; }
[ "$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/library"}}{{.RW}}{{end}}{{end}}' $C)" = false ] && ok "games folder is read-only" || die "The games folder is not read-only."
[ "$(docker inspect -f '{{.HostConfig.Memory}}' $C)" = 268435456 ] && ok "memory limit is 256 MB" || die "The memory limit is missing."
[ "$(docker exec $C id -u)" = "${OWNER%:*}" ] && ok "runs as user ${OWNER%:*}, not root" || die "It runs as the wrong user."
curl -fsS -o /dev/null http://127.0.0.1:8585/ && ok "family page answers on 8585" || die "The family page doesn't answer."
curl -fsS -o /dev/null http://127.0.0.1:8586/arcade.js && ok "game files answer on 8586" || die "The game files don't answer."
echo "   using now: $(docker stats --no-stream --format '{{.MemUsage}}' $C)"

ip=$(tailscale ip -4 2>/dev/null | head -1 || true)
say "Done"
echo "   Family page: http://${ip:-$(hostname)}:8585"
echo "   Manager:     http://${ip:-$(hostname)}:8585/admin"
echo "   The manager password is in $DATA/admin-password.txt"
