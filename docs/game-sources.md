# Game sources

Where each game comes from, how it has to run, and what has to be done to it before the
arcade can show it. Checked 27 December 2026.

**What "checked" means here.** Every repository link below was confirmed to exist on GitHub
on that date. The licence column is what the project's roster recorded, and it has **not**
been re-read from the repository. Read the `LICENSE` file in each clone before the game goes
in, and stop on anything that has no licence file, unless this list records permission
granted by the author.

**House rules that apply to all of them.**

- Tailscale only. No port forwarding, no public tunnel, ever.
- Clones of commercial games and fan-works are personal use for this household only.
- The library folder is read only to the arcade. Games are placed by hand, never deleted
  automatically.
- A new game arrives hidden. It only appears to the family after it is given a genre and a
  device setting in the manager.

---

## How to install a static game

A static game is a folder of files that a web server can hand out as they are. These drop
straight into the library.

```sh
# 1. Clone into a scratch folder, not into the library
cd /tmp
git clone --depth 1 https://github.com/OWNER/REPO.git game-src

# 2. Read the licence before going further
cat game-src/LICENSE*        # stop here if there is no licence file

# 3. Check it is really static: an index.html at the top, no build step in the README
ls game-src/index.html

# 4. Drop the .git folder and anything that is not the game
rm -rf game-src/.git

# 5. Move it into the library under a plain lowercase slug
mv game-src /mnt/user/games/html/my-game

# 6. Fix ownership so the arcade can read it
chown -R 99:100 /mnt/user/games/html/my-game
```

Then add the two files the arcade wants, inside the game folder:

**`game.json`**

```json
{
  "title": "My Game",
  "description": "One line the family will read.",
  "genre": "puzzle-logic",
  "players": { "minP": 1, "maxP": 1 },
  "platform": "touch",
  "metric_type": "score",
  "entry": "index.html",
  "thumb": "thumb.svg"
}
```

`platform` is `touch`, `both` or `desktop-only`. `metric_type` is `none`, `score`, `points`,
`wins`, `waves`, `progression`, `time`, `completion_time`, `guesses` or `moves`.

**The score hook**, added to the game's entry HTML so scores reach the leaderboard:

```html
<script src="/arcade.js"></script>
```

and then, wherever the game ends a round, one line of its own code:

```js
Arcade.score(finalScore);
```

Without that line the game still plays, but the manager flags it as having no hook and no
scores are ever saved.

Last, rescan from the manager at `/admin` so the new folder is picked up.

## How to install a game that needs a build

Some of these are source code, not a finished page. The README says `npm install` and
`npm run build`. Build it on the server or on a PC, then treat the **output folder**
(`dist`, `build` or `public`) as the static game and follow the recipe above.

## How to install a game that needs its own server

These are not folders. Each one is a program that has to keep running, with its own port and
usually its own container. They do not go in `/mnt/user/games/html` and the arcade cannot
scan them. Each needs its own Compose service, its own port from the port register, and a
link added to the arcade by hand. Treat each as a separate small project, one at a time, and
check memory with `docker stats` before adding the next.

---

## Batch 1 — the five to start with

Static or near enough, phone friendly, and all with a real licence.

| Game | Repository | Licence on record | Notes |
|---|---|---|---|
| Klondike Solitaire | https://github.com/AashishChakravarty/solitaire | MIT | Static. Scores as `score`. |
| Mahjong (solitaire) | https://github.com/ffalt/mah | MIT | Ships a Docker image too, but a static build works. 56 boards, built-in tutorial. Metric `time`. |
| Wordle | https://github.com/modem7/react-wordle | MIT | Chosen 27 Dec 2026. React and Tailwind, so `npm install` then a build; serve the build output as a static folder rather than running its Docker image. Archived by its owner in May 2023, so it gets no further changes — fine for a word game on the tailnet. Its words will not match the New York Times puzzle of the day. Sharing needs HTTPS, so expect that button not to work. Metric `guesses`. |
| Vampire Survivors (canvas) | https://github.com/ricardo-foundry/canvas-vampire-survivors | MIT | Static, on-screen joystick, iOS polish. Test on a real iPhone; if it misbehaves, swap in neon-survivor below. |
| Match-3 | https://github.com/remarkablegames/match3 | MIT | Static. Touch, mouse and keyboard all work. Metric `score`. |

---

## Static, drop straight in

| Game | Repository | Licence on record | Notes |
|---|---|---|---|
| Hextris | https://github.com/Hextris/hextris | GPL-3.0 | **Strip the Monero miner `<script>` from `index.html` before installing.** Unmaintained since 2023. |
| VoxJong (3D mahjong) | https://github.com/LayoutitStudio/voxjong | GPL-3.0 | Static, CSS 3D. |
| SET solitaire | https://github.com/grigorysolomatov/set-game | confirm | Static. |
| neon-survivor | https://github.com/majeongsu72-jpg/neon-survivor | confirm | Zero build, native ES modules. The backup for Vampire Survivors. |
| Neon Pinball | https://github.com/pookyl/pinball | confirm | Static. |
| Grooveline Pinball | https://github.com/nexlineai/grooveline-pinball | confirm (fonts OFL) | Has its own score API — point it at `/api/scores`. The cleanest hook example of the lot. |
| FireRed-RPG | https://github.com/blackscythe123/FireRed-RPG | fan-work, Nintendo IP | Personal use, tailnet only. On-screen D-pad, 20 species, save codes. |
| conducted | https://github.com/githumps/conducted | fan-work | Personal use, tailnet only. Also the source of the `mobile-controls.js` touch layer to lift into keyboard-only games. |
| Ludus | https://github.com/Mcfunkypants/Ludus | MIT | Platformer. Metric `completion_time`. |
| Endless Runner ("Cyber Horizon") | https://github.com/MehediNoorNeo/Endless-Runner-Game | MIT | Static. On-screen touch buttons and swipe, desktop keyboard too. |
| Metro Dash 3D | https://github.com/mohamed-ibrahim-hamdi/endless-runner | **Cleared by the author, 27 December 2026.** No licence file in the repo, so keep the written permission with the project records. | The stranger runner, and the easiest 3D game on this list: five files, Three.js vendored in the repo, no build step and no CDN call, so it works with no internet. Subway-Surfers-style with original art. 1.2 MB. |
| Endless Runner (Ultimate Edition) | https://github.com/faizankhan1428/Endless_Runner_Game | **Cleared by the author, 27 December 2026.** README says MIT but the repo has no licence file; keep the permission with the project records. | Canvas, mobile-responsive, with power-ups, difficulties and daily challenges. It carries a `package.json` and a `vercel.json`, but the game itself is `index.html` plus `assets` and `scripts` — serve the folder and check it runs before assuming a build is needed. |
| Arkanoid | https://github.com/bocaletto-luca/Arkanoid | GPL-3.0 | Static, several input types. |
| PlugIdle | https://github.com/NickOverstreet/PlugIdle | confirm | Saves to the browser today. Server saves would need the sign-in work, which is not built. |
| LineSledder | https://github.com/Logdegret/LineSledder | confirm | A toy, no leaderboard. `metric_type: none`. |
| Armor Alley | https://github.com/scottschiller/ArmorAlley | code open, art by permission | Plays solo from a folder. Its online mode needs a server. |
| Tower Defense (no build) | https://github.com/oldj/html5-tower-defense | MIT, licence file read 27 Dec 2026 | Ships a prebuilt `build/` folder, so the game drops in with no build step at all — serve `build/` and point `entry` at `td.html`. No touch handling found in the code, so install as `desktop-only`. |
| Tower Defense (3D) | https://github.com/Casmo/tower-defense | MIT | Three.js, solo. Kept as a second option. |
| Crossword (exolve) | https://github.com/viresh-ratnakar/exolve | MIT | A crossword engine, not puzzles. You supply the puzzles, and the timer needs hooking. |
| Neon Racer | https://github.com/superagenticuser/lowpoly-racer | confirm | Solo time trial, not multiplayer. |

### Static but needs work first

| Game | Repository | What it needs |
|---|---|---|
| Classic shmup | https://github.com/Chmood/shmup | Touch controls |
| Shadow shmup | https://github.com/flo-bit/shadow-shmup | Touch controls. Licence is CC BY-NC, so personal use only. |
| Sokoban | https://github.com/klevze/sokoban | Swipe or D-pad |
| Asteroids | https://github.com/dmcinnes/HTML5-Asteroids | Chosen 27 Dec 2026. MIT, static, no build. It carries an `ipad.js`, so some touch support exists, but nobody has tested it — install as `desktop-only` and promote it to `touch` only after someone plays it on a phone. The code is old, down to jQuery 1.4.1. |
| Open Tower Defense | https://github.com/lorgan3/open-td | Build step (vite). **The pick of the tower defenses.** GPL-3.0, licence file read 27 Dec 2026. The play area grows outward each wave instead of following a fixed path, and its 1.0.0 release was a mobile pass over the menus. Touch handling is in the renderer, so `touch` is likely, but test it. The repository is 41 MB of art, so clone with `--depth 1`. Solo only. |
| void-runner | https://github.com/s71601500-prog/void-runner | Build step (vite). **Cleared by the author, 27 December 2026**; no licence file in the repo, so keep the permission with the project records. Neon 3D runner with touch controls, a quadcopter pilot, and upgrades bought with collected cores. Progress saves to the browser. |
| Slay the Web | https://github.com/oskarrough/slaytheweb | Build step |
| Monkeytype | https://github.com/monkeytypegame/monkeytype | Build step, frontend only. Keyboard game, so `desktop-only`. |
| open-taiko | https://github.com/sammwyy/open-taiko | You supply songs and beat charts per song. The slowest of these to finish. |
| Pinball2DMulti | https://github.com/gunstein/Pinball2DMulti | Rust and WebAssembly build. Heavier than the rest. |

---

## Needs its own server — not folder installs

One at a time, each with its own container and port.

| Game | Repository | Shape |
|---|---|---|
| GameNest | https://github.com/absswds/GameNest | Apache-2.0, licence read 31 Dec 2026. **A server, not a folder.** 51 LAN board, card and party games; has a Dockerfile and compose file. |
| TDOnline (co-op tower defense) | https://github.com/maxicorppllc/TDOnline | **Kept 31 Dec 2026. Ask the author first: no licence on record.** Has a Dockerfile. Desktop only. |
| Defend the Crystal (co-op tower defense) | https://github.com/satoLG/defend_the_crystal | **Kept 31 Dec 2026. Ask the author first: no licence on record.** Static client plus small server on port 3001. Best phone fit. |
| Codenames | https://github.com/Schluggi/codenames | Docker image. Classic and picture modes. The easiest of this group. |
| Coup | https://github.com/8tp/Coup | Node. Has AI opponents. |
| Fake Artist | https://github.com/kcgidw/fao | Node. Draw on your phone. |
| Secret Hitler | https://github.com/Allexandere/SH | Node, no database. Art is CC BY-NC-SA. |
| scribble.rs | https://github.com/scribble-rs/scribble.rs | Go, Docker. Draw and guess. |
| Werewolf | https://github.com/AlecM33/werewolf | Node. Deals hidden roles to each phone. |
| binb | https://github.com/lpinca/binb | Node plus Redis. Guess the song. |
| Claude Ware | https://github.com/guillermoscript/minigames | **Cleared by the author, 27 December 2026.** The repository still carries no licence file, so keep the author's written permission with the project records, and keep the game on the tailnet for this household. Needs PocketBase. 156 microgames and 8 party modes, with its own scoreboard. |
| VirtualTabletop | https://github.com/arnoldsmith86/virtualtabletop | Official Docker, no database. Brings chess and much else. |
| mario-catan | https://github.com/MarioCakeDev/mario-catan | Node, mobile first. Catan clone, personal use. |
| Terraforming Mars | https://github.com/terraforming-mars-ce/terraforming-mars | Node plus Postgres. Cramped on a phone. |
| Star Realms | https://github.com/shawnt1790/star-realms-app | Needs a Dockerfile written. State is in memory. |
| gamehub | https://github.com/Host-It-Labs/gamehub | Original designs, so the licence is clean. |
| Mahjong (4 player) | https://github.com/sshield01/mahjong | Needs a Dockerfile. Author says it is not thoroughly tested. |
| TOSIOS | https://github.com/halftheopposite/TOSIOS | Node. Top-down shooter. |
| Tanks | https://github.com/x100proof/tanks | Node. |
| Websocket tank | https://github.com/JoshCap20/websocket-multiplayer-tank-game | Node. |
| Suroi | https://github.com/HasangerGames/suroi | Battle royale, heavier. |
| survev | https://github.com/survev/survev | Battle royale, heavier. |
| Stendhal | https://github.com/arianne/stendhal | Java. The heaviest thing on the list. Leave it until last and watch memory. |

---

## Added 31 December 2026

Sources traced on 31 December 2026. Each repository link below was confirmed to exist; read
its licence file before installing.

| Game | Source | Notes |
|---|---|---|
| Tower (stack) | https://github.com/iamkun/tower_game | MIT |
| Infectors | https://github.com/satanas/infectors | CC BY-NC-SA, personal use |
| Solo trivia | https://github.com/splode/open-trivia-app | Licence not checked. Uses Open Trivia questions, so it may need internet |
| QuizDock | https://github.com/quizdock/quiz-dock | Server install: needs PostgreSQL and Redis |
| micro-racing | https://github.com/Mati365/micro-racing | Server install. MIT on record. Keyboard only |
| Flappy Race | https://github.com/Jibby-Games/Flappy-Race | Godot build. MIT on record |
| Fodi Free Survivors | https://fodi.itch.io/free-version-survivors | Download the HTML5 zip. Code MIT, art CC-BY |
| Picross | https://github.com/davidje13/nonogram | A new suggestion, not on the roster. GPL-3.0 per a repository index; check the file |

Still no link: Zuma (the roster names a CodePen called "SVG Path Zuma"), Seedship (by John
Ayliff) and Twine stories (Twine is a writing tool, so stories have to be chosen or written).

Three more roster links are dead and should be treated as gone. Do not clone these; they
return nothing.

- `https://github.com/cwackerfuss/react-wordle` — the roster recorded only the name
  `reactle`, which points here. **Settled:** Wordle is now `modem7/react-wordle`, in batch 1.
- `https://github.com/dmcinnes/asteroids` — the name was wrong. **Settled:** Asteroids is now
  `dmcinnes/HTML5-Asteroids`, under "static but needs work".
- `ayhoung/open-tower-defense` — **the roster was right and this repository was real.** A
  cached copy of its README describes exactly what the roster recorded: a co-op multiplayer
  maze tower defense in TypeScript and three.js, with a solo mode, co-op invite links and
  five-letter codes, one Node process serving both the built client and the multiplayer on a
  single port, and a Dockerfile on port 5200. It has since been deleted or made private: the
  page now errors and git cannot reach it. Nothing can be done with it unless the author
  restores it, which is worth an ask, because it was the best-shaped fit of anything found.
  **Settled for solo play:** `lorgan3/open-td`, with `oldj/html5-tower-defense` as the
  no-build fallback. For co-op, see the candidates below.
- `SceneCraft/stunt-run` — never a GitHub project. Stunt Run is a free endless runner on a
  film backlot that plays in the browser at `scenecraft.ink/games/stunt-run`; SceneCraft is a
  website, not a GitHub account, so there was nothing to clone. Playable there, not
  self-hostable. The "weird endless runner" slot is still open — see below.

### Co-op tower defense — TDOnline and Defend the Crystal kept, neither installed yet

Co-op browser tower defense does exist, contrary to the first pass on this list. Six were
examined on 27 December 2026. The problem is not that they don't exist, it is that the two
with clean licences are old and built for a mouse, while the three that play well on a phone
carry no licence at all. Nothing here is installed yet. TDOnline and Defend the Crystal were kept on 31 December 2026.

| Repo | Licence | Co-op | Touch | Last commit | Running it |
|---|---|---|---|---|---|
| https://github.com/towerstorm/game | **Apache-2.0** | up to 5 players | touch code in the frontend | Sep 2018 | CoffeeScript and PixiJS, 41 MB. A 2013-era stack — real work to stand up. |
| https://github.com/project-trio/td | **ISC** | multiplayer | none found | Aug 2021 | three.js, Vue and socket.io. No Dockerfile. Mouse game. |
| https://github.com/satoLG/defend_the_crystal | **none** | 1–4, pick a class | **yes** | Sep 2026 | Node and Socket.IO, authoritative server, ~18 Hz snapshots. npm workspaces monorepo. The best phone fit of the six. |
| https://github.com/maxicorppllc/TDOnline | **none** | yes, party codes | **no — see below** | Oct 2026 | **Has a Dockerfile.** One command serves client and server on one port. The easiest to run. |
| https://github.com/ROOZ-BEH-T2565/tower-defense | **none** | 2–4, shared base and gold | none found | Nov 2026 | `node server/server.js` on port 8080, built for everyone on one network. The host's browser runs the simulation, which means the game ends if the host closes the tab. |
| https://github.com/mniedermaier/ZAStd | not checked | yes | — | — | Co-op runs through Supabase, a cloud service. **Fails the tailnet rule** unless Supabase is self-hosted too. |

**Closest to the lost original:** `satoLG/defend_the_crystal` on the game itself — three.js
in 3D, towers built as a maze, a lobby with five-letter room codes, upgrade and sell, wave
after wave — everything but the packaging. `maxicorppllc/TDOnline` is closest on packaging:
one Node process serving client and multiplayer on one port, a Dockerfile, and a solo
practice mode against bots, exactly as the original was built. Neither is both.

#### TDOnline, actually run and looked at — 27 December 2026

It was installed and played in a browser here, rather than judged from its README.

- **It works, and it installs in seconds.** One real dependency. `npm ci` then `npm run dev`
  serves the game and the multiplayer on one port. It wants Node 24; it ran on Node 22 with a
  warning.
- **The game:** pixel-art top-down. Everyone spawns around a portal with two minutes to build,
  then the horde pours out and rushes every base at once, with a miniboss every five waves.
  When a base falls, its share of the horde moves to its neighbours, so helping each other is
  the point. Thirty waves. Map sizes for 4, 8 or 16 players. There is a walkable builder
  character, a six-tower hotbar with prices, a shockwave ability, a minimap, and chat. The
  offline practice mode fills the other bases with bots who chat.
- **It is not a phone game as it stands.** At iPhone size the top bar is cut off, the minimap
  lands on top of the chat, and the whole tower hotbar is off the bottom of the screen. There
  are no on-screen controls. Install it `desktop-only` unless someone does the layout work.
- **No controller support, in this or any of them.** Six tower defenses were searched for
  Gamepad API code on 27 December 2026 — TDOnline, defend_the_crystal, project-trio/td,
  ROOZ-BEH, open-td and html5-tower-defense — and not one mentions a gamepad anywhere.
  TDOnline's scheme is mouse-anchored: pick a building with keys 1 to 6 then **click a tile**
  to place it, right-click to move the builder or cancel, U to upgrade, X to sell, WASD to pan,
  wheel to zoom, Space to jump to your base, R to ready up. Everything that happens at a
  *place* needs a pointer, so a controller only works through cursor emulation, which means
  steering a mouse with a thumbstick. If controller play ever matters, TDOnline is still the
  most adaptable of the six, because it already has a builder character that placement could
  be anchored to instead of the cursor.
- **On the household's Retroid handheld (1240×1080 near-square screen, D-pad, no analog
  sticks), it does not work either.** Rendered at that viewport, the top bar overlaps itself,
  the minimap covers half the tower hotbar and the chat covers the other half. The D-pad also
  rules out the cursor-emulation route, since placing a tower means pointing at a tile. On
  that device the touchscreen is the only usable input, which makes `defend_the_crystal`, the
  one candidate with real touch handling, the better bet of the two.
- **It pulls a font from Google.** Harmless, but on a tailnet with no internet it falls back to
  a system font. Vendor the font into the folder if that matters.

#### If `defend_the_crystal` is the one chosen — what hosting it actually takes

Its README describes a Vercel-and-Render deployment, which reads as cloud-only. It isn't. The
code resolves its own server address, so a tailnet install is mostly config:

1. **Build the client** with `npm ci && npm run build` in the repo root, and drop the web
   build output into the library as an ordinary static game folder. No `VITE_SERVER_URL` is
   needed: with that variable blank, the client connects to `http://<whatever host the page
   was opened on>:3001`, so it follows the Tailscale address or the LAN address by itself.
2. **Run the server** as its own small container: one dependency (socket.io) and
   `node src/index.js`, with `PORT` from the environment. No Dockerfile ships with it, so
   write a five-line one. It answers on `/health`, which suits the usual verify step.
3. **Set `CLIENT_ORIGINS`** — this is the one step that will otherwise waste an evening. By
   default the server accepts browser origins only from localhost and `*.vercel.app`, so a
   page served from Gondor is refused with "origin not allowed". Set `CLIENT_ORIGINS` to both
   origins the family uses, comma-separated: the Tailscale one and the LAN one, each with the
   games port.
4. **Register the new port** (3001 by default) alongside 8585 and 8586, and never forward it.
5. **Leave the TURN variables unset.** The game has an optional WebRTC path with TURN
   settings for hostile networks; over Tailscale, direct connections should work. Whether any
   co-op mode depends on that path is the one thing to test rather than assume.
6. **Scores** would be `waves`, and the arcade hook has to be added by hand, or the game gets
   marked leaderboard-exempt.

None of the three recent ones mentions a licence even in its README. Given that four authors
have already granted permission when asked, the two worth asking are **satoLG** (best on
phones) and **maxicorppllc** (easiest to run), and **ayhoung**, to restore the original.

### The stranger-runner slot is filled

Three runners had no licence file when checked on
27 December 2026 and their authors were asked; all three granted permission the same day, so
Metro Dash 3D, Endless Runner (Ultimate Edition) and void-runner are now on the list above.

## Games cleared by their author rather than by a licence

Four games here carry no licence file and are installed on the author's written permission
instead: **Claude Ware**, **Metro Dash 3D**, **Endless Runner (Ultimate Edition)** and
**void-runner**. For each, keep the author's message with the project records, because the
repository shows nothing. Permission given to this household is not a public licence, so
these four stay on the tailnet and are not re-shared, and none of them may be used as a
reason to relax the licence rule for anything else.

## Deliberately left out

- **PolyTrack** — sold as a paid game. The GitHub copies look like unofficial re-hosts.
- **Among Us in any form** — not being pursued.
- Anything with no licence file, until its author grants one. Claude Ware was in this group
  and has now been cleared.
