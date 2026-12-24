# Jelly Arcade

A small self-hosted arcade for HTML games. One container gives you:

- a family page with this week's starred games, house favorites and leaderboards
- a manager for you, where you choose what is out and see the coming schedule
- automatic rotation, as simple or as detailed as you like
- five starter games: 2048, Snake, Sudoku, Minesweeper and Memory Match

Drop a game's folder into a share and it turns up in the manager. The arcade only reads that folder, and it needs no internet once running.

## Install

You need Docker with Compose. On Unraid, install the Compose Manager plugin first. The commands below use Unraid paths; change them in `.env` for other servers.

1. Get the files onto the server, for example into `/mnt/cache/appdata/jelly-arcade-src`, with `git clone` or by downloading the ZIP from GitHub.
2. In that folder:

   ```
   cp .env.example .env
   mkdir -p /mnt/user/games/html /mnt/cache/appdata/arcade-manager
   cp -rn starter-games/* /mnt/user/games/html/
   chown -R 99:100 /mnt/user/games/html /mnt/cache/appdata/arcade-manager
   ```

3. Edit `.env` to set the arcade's name, your time zone and any other folders.
4. Start it, either way:
   - **From the ready-made image:** `docker compose up -d`. While this repository is private, first run `docker login ghcr.io` with your GitHub name and a token that has only the `read:packages` permission.
   - **Built on your server:** `docker build -t jelly-arcade .` with `ARCADE_IMAGE=jelly-arcade` in `.env`, then `docker compose up -d`.
5. Read the manager password with `cat /mnt/cache/appdata/arcade-manager/admin-password.txt`. To choose your own, edit that file.
6. Open `http://your-server:8585`, then `/admin` for the manager, and press "Show all" on the starter games.

`docker inspect arcade-manager --format '{{.State.Health.Status}}'` should say `healthy`.

To update from the image: `docker compose pull && docker compose up -d`. Your games, scores and settings stay.

**Keep ports 8585 and 8586 on your home network or a private VPN such as Tailscale. Do not forward them on your router.**

## Add a game

Copy its folder into `/mnt/user/games/html`. The arcade looks every 15 minutes, or press "Scan now". It opens `index.html`, or the only .html file in the folder, and also looks in `dist`, `build`, `public`, `docs`, `www`, `game` and `src`. Then set the genre and device in the manager.

A `game.json` in the folder fills these in for you. Every line is optional, and anything you change in the manager wins over it:

```json
{"title": "Snake", "description": "Eat apples.", "genre": "action-arcade", "subgenres": ["arcade-casual"],
 "players": "1-2", "platform": "both", "metric_type": "points", "cap": 286, "thumb": "thumb.svg"}
```

`platform`: `touch`, `both`, `desktop-only`. `metric_type`: `none`, `score`, `points`, `wins`, `waves`, `progression`, `time`, `completion_time`, `guesses`, `moves`. For the last four, lower is better, and times are in seconds.

## Give a game a leaderboard

Add `<script src="/arcade.js"></script>` to its page and call `Arcade.score(number)` when a round ends. The arcade asks for a name and saves the score.

## How rotation works

Hidden games never appear by themselves. Waiting games arrive over time. Shown games are always playable. Each rotation stars a few shown games: never-starred games go first, then whoever has waited longest.

Pick a mode under Rules:

- **Simple:** choose how often stars change and how many there are. Waiting games all come out at the next change. Nothing becomes a staple by itself, and staples you already have stay.
- **Advanced:** also set what each slot prefers, how many waiting games arrive and when they get a star, who sits out after a turn, what happens to spare slots, how starred games become staples and how staples leave.

Switching to Simple keeps your Advanced choices for later. "Preview" shows the coming rotations before you save, and changes apply from the next rotation.

- Staples are always out and never starred.
- A play counts after 20 seconds, once per person per 10 minutes.
- Each rotation starts the day the last one ended. If the server was off, missed rotations are skipped.

## Portal and Homarr

- Tile: put `http://your-server:8585/widget` in an iframe widget.
- Data: `http://your-server:8585/api/arcade` gives the starred games as JSON.

## Safety

- Downloaded games run from port 8586, a separate address inside a sandboxed frame, so they can't read or press anything in the manager. All games do share one browser storage area with each other.
- Leaderboards run on trust. Anyone who can open the arcade can send a score under any name; you can remove scores on each game's page.
- Backups of the database are made daily in `/mnt/cache/appdata/arcade-manager/backups`, and the last 14 are kept. Losing the database loses scores and settings, never games.

## Tests

`pip install -r requirements.txt pytest && python -m pytest tests`

## Licence

MIT for the code and starter games, see [LICENSE](LICENSE). The Archivo font is under the SIL Open Font License, see `app/static/archivo-LICENSE.txt`. Games you add keep their own licences.
