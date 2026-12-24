# Jelly Arcade

A small self-hosted arcade for HTML games. One container gives you:

- a family page with this week's starred games, house favorites and leaderboards
- a manager for you, where you choose what is out and see the coming schedule
- automatic rotation, as simple or as detailed as you like
- five starter games: 2048, Snake, Sudoku, Minesweeper and Memory Match

Drop a game's folder into a share and it turns up in the manager. The arcade only reads that folder, and it needs no internet once running.

## Install

You need Docker with Compose. On Unraid, install the Compose Manager plugin first.

**With Claude Code:** open this folder in Claude Code on a computer that can reach your server and ask it to install the arcade. `CLAUDE.md` tells it how.

**By hand:**

1. Copy this folder to the server, for example to `/mnt/cache/appdata/jelly-arcade-src`.
2. In that folder, on the server: `ARCADE_NAME="Our Arcade" TZ=America/New_York ./install.sh`
3. Read the manager password with `cat /mnt/cache/appdata/arcade-manager/admin-password.txt`. To choose your own, edit that file.
4. Open `http://your-server:8585/admin`, sign in, and press "Show all" on the starter games.

`install.sh` checks the server, makes the folders, builds the image, starts it and verifies the result. Settings are in `.env`; the defaults suit Unraid, so on other servers copy `.env.example` to `.env` and change the folders first.

**To update,** copy the new files over the old ones and run `./install.sh` again. Your games, scores and `.env` stay, the scores are backed up first, and it returns to the previous version if the new one won't start.

To use the ready-made image instead of building, remove the `ARCADE_IMAGE` line from `.env`. While this repository is private that also needs `docker login ghcr.io`.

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
