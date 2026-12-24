# Jelly Arcade: notes for Claude Code

A self-hosted arcade for HTML games: Flask + SQLite in one container. README.md explains what it does.
The person running it may not be technical. Explain in plain words, do the typing for them, and ask before anything that changes their server.

## Put it on the server (first install and updates use the same steps)

**Start from what you already know.** If you have worked with this person's server before, use the access, address, folders and house rules you already have, from your memory, their own CLAUDE.md files or earlier notes. Don't redo setup that works, and don't ask for what you can look up. Their house rules win over the example paths here, but not over the "Never" list. Ask one question only if something you need is really missing.

`SERVER` below means however you already reach it. If you are running on the server itself, skip the `ssh` and `scp` parts and run the same commands there. Everything on the server goes through `install.sh`.

1. **Connect** the way you normally do, and check it still works, for example with `ssh -o BatchMode=yes root@SERVER true`. Only if there is no working access, set up a key with the person: make one if needed (`ssh-keygen -t ed25519`), show them the **public** key, and have them add it. On Unraid that is Users > root > SSH authorized keys, and SSH is switched on under Settings > Management Access. Never ask for the root password in chat.
2. **Look, change nothing.** `ssh root@SERVER 'docker ps --format "{{.Names}} {{.Ports}}"; docker compose version; free -m; df -h /mnt/cache /mnt/user; ls /mnt/user/games/html 2>/dev/null'`. Look for an earlier arcade, games already in that folder, and anything on ports 8585 or 8586. Existing games stay as they are and will show up in the manager. Say what you found, and what will be created, then wait for a yes. If the cache pool has another name, use it in every path below and in `.env`.
3. **Copy the files.** This never touches the server's `.env`:

   ```
   git archive -o arcade.tar HEAD
   ssh root@SERVER 'mkdir -p /mnt/cache/appdata/jelly-arcade-src'
   scp arcade.tar root@SERVER:/mnt/cache/appdata/jelly-arcade-src/
   ssh root@SERVER 'cd /mnt/cache/appdata/jelly-arcade-src && tar -xf arcade.tar && rm arcade.tar'
   ```

   Delete the local `arcade.tar` afterwards.
4. **Install.** The name and time zone are only used the first time, when `.env` is made:
   `ssh root@SERVER 'cd /mnt/cache/appdata/jelly-arcade-src && ARCADE_NAME="NAME" TZ=ZONE ./install.sh'`
   It checks the server, backs up the scores on an update, builds, starts, verifies, and goes back to the previous version if the new one won't start. If it says STOPPED, explain why and agree on the fix. Don't work around a check.
5. **Check from this computer,** not only from the server: `http://SERVER:8585/healthz` says `ok`, and `http://SERVER:8586/arcade.js` loads.
6. **Hand over.** Update your own notes about this server with what is now running, where, and how to update it. Give them the family and manager addresses. For the password, have them run this in the server's own terminal: `cat /mnt/cache/appdata/arcade-manager/admin-password.txt`. Then they open `/admin`, sign in and press "Show all" on the starter games.

### Never

- Read, print or copy `admin-password.txt`, `session-key.txt` or the database.
- Forward ports 8585 or 8586, or put them behind a public tunnel or proxy. Home network and private VPN only.
- Make the games folder writable, run the container as root, or loosen anything in `docker-compose.yml` to get past an error.
- Stop, change or remove other containers, shares or files, or run `docker system prune`.
- Set `ADMIN_USERS` or `TRUSTED_PROXIES` unless a sign-in proxy is really in front, and then only with that proxy's own network.

### Undo

`ssh root@SERVER 'cd /mnt/cache/appdata/jelly-arcade-src && docker compose down'` stops and removes the container. Games, scores and settings stay. Only delete those folders if the person asks for it by name.

## Work on the code

- `python -m pytest tests` after `pip install -r requirements.txt pytest`. Every rotation rule must keep the forecast equal to what then happens; `tests/test_engine.py` checks that over random setups.
- `app/rotation.py` is the engine, `app/scanner.py` reads the games folder, `app/db.py` is storage, `app/app.py` holds both web servers.
- Pushing to `main` runs the tests, runs `install.sh` for real, and publishes the image.
- Nothing personal goes in this repository: no family names, addresses or passwords. Those belong in `.env`, which git ignores.
