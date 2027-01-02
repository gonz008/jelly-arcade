"""SQLite storage. One file, /data/arcade.db. The games folder is the source of truth:
losing this file loses curation, scores and history, never games."""
import json, os, sqlite3, threading, time

DATA = os.environ.get("DATA_DIR", "/data")
_local = threading.local()

SCHEMA = """
CREATE TABLE IF NOT EXISTS game(
  slug TEXT PRIMARY KEY, folder TEXT UNIQUE NOT NULL,
  title TEXT NOT NULL DEFAULT '', description TEXT NOT NULL DEFAULT '',
  genre TEXT NOT NULL DEFAULT '', subs TEXT NOT NULL DEFAULT '[]',
  min_p INTEGER NOT NULL DEFAULT 1, max_p INTEGER NOT NULL DEFAULT 1,
  platform TEXT NOT NULL DEFAULT '', metric TEXT NOT NULL DEFAULT 'none', cap REAL,
  entry TEXT NOT NULL DEFAULT '', thumb TEXT NOT NULL DEFAULT '',
  embed_path TEXT NOT NULL DEFAULT '',
  hook INTEGER NOT NULL DEFAULT 0, missing INTEGER NOT NULL DEFAULT 0,
  edited TEXT NOT NULL DEFAULT '[]',
  state TEXT NOT NULL DEFAULT 'hidden' CHECK(state IN('hidden','waiting','shown')),
  shown_at REAL, last_star INTEGER, first_seen REAL NOT NULL, last_seen REAL NOT NULL);
CREATE TABLE IF NOT EXISTS staple(slug TEXT PRIMARY KEY, since REAL NOT NULL, why TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS rotation(idx INTEGER PRIMARY KEY, start TEXT NOT NULL, end TEXT NOT NULL, detail TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS pin(idx INTEGER NOT NULL, letter TEXT NOT NULL, slug TEXT NOT NULL, PRIMARY KEY(idx,letter));
CREATE TABLE IF NOT EXISTS score(id INTEGER PRIMARY KEY, slug TEXT NOT NULL, player TEXT NOT NULL, value REAL NOT NULL, ts REAL NOT NULL);
CREATE INDEX IF NOT EXISTS score_slug ON score(slug,value);
CREATE TABLE IF NOT EXISTS play(id INTEGER PRIMARY KEY, slug TEXT NOT NULL, player TEXT NOT NULL, ts REAL NOT NULL);
CREATE INDEX IF NOT EXISTS play_slug ON play(slug,ts);
CREATE TABLE IF NOT EXISTS event(id INTEGER PRIMARY KEY, ts REAL NOT NULL, kind TEXT NOT NULL, text TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT NOT NULL);
"""

# CREATE TABLE IF NOT EXISTS leaves a table that already exists alone, so a new
# column needs an ALTER. Each entry here runs once, only where it is missing.
ADD_COLUMNS = [("game", "embed_path", "TEXT NOT NULL DEFAULT ''")]


def migrate(c):
    for table, col, decl in ADD_COLUMNS:
        if col not in {r["name"] for r in c.execute(f"PRAGMA table_info({table})")}:
            c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")


TAGS = {
 "genres": [["action-arcade","Action & Arcade"],["puzzle-logic","Puzzle & Logic"],["strategy-tactics","Strategy & Tactics"],
            ["party-social","Party & Social"],["rpg-adventure","RPG & Adventure"],["online-competitive","Online Competitive"],["skill-chill","Skill & Chill"]],
 "subs": [["arcade-casual","Arcade / Casual"],["breakout","Breakout"],["asteroids","Asteroids"],["shoot-em-up","Shoot-'em-up"],
          ["endless-runner","Endless runner"],["pinball","Pinball"],["survivors","Survivors"],["logic-puzzle","Logic puzzle"],["match-3","Match-3"],
          ["sokoban","Sokoban"],["word","Word"],["solitaire","Solitaire"],["mahjong","Mahjong"],["memory","Memory"],["tower-defense","Tower defense"],
          ["tanks","Tanks / Artillery"],["deck-builder","Deck-builder"],["board","Board / Strategy"],["microgames","Microgames"],["draw-and-guess","Draw and guess"],
          ["social-deduction","Social deduction"],["music-party","Music party"],["trivia","Trivia"],["mmorpg","MMORPG"],["creature-rpg","Creature RPG"],
          ["platformer","Platformer"],["interactive-fiction","Interactive fiction"],["battle-royale","Battle royale"],["shooter","Shooter"],
          ["racing","Racing"],["rhythm","Rhythm"],["typing","Typing"],["idle","Idle"],["sandbox","Sandbox"]]}


def conn():
    path = os.path.join(DATA, "arcade.db")
    c = getattr(_local, "c", None)
    if c is None or _local.path != path:
        os.makedirs(DATA, exist_ok=True)
        c = sqlite3.connect(path, timeout=15, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA); migrate(c)
        _local.c, _local.path = c, path
    return c


class tx:
    """with tx() as c: ... commits together or not at all."""
    def __enter__(self):
        self.c = conn(); self.nested = self.c.in_transaction
        if not self.nested: self.c.execute("BEGIN IMMEDIATE")
        return self.c
    def __exit__(self, et, *_):
        if not self.nested: self.c.execute("ROLLBACK" if et else "COMMIT")


def rows(q, *a): return conn().execute(q, a).fetchall()
def row(q, *a): return conn().execute(q, a).fetchone()
def run(q, *a): return conn().execute(q, a)
def get(k, default=None):
    r = row("SELECT v FROM kv WHERE k=?", k)
    return json.loads(r["v"]) if r else default
def put(k, v): run("INSERT INTO kv VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", k, json.dumps(v))
def log(kind, text): run("INSERT INTO event(ts,kind,text) VALUES(?,?,?)", time.time(), kind, text)


def game(r):
    g = dict(r); g["subs"] = json.loads(g["subs"]); g["edited"] = json.loads(g["edited"]); return g
def games(where="1", *a): return [game(r) for r in rows(f"SELECT * FROM game WHERE {where} ORDER BY title COLLATE NOCASE", *a)]
def one(slug):
    r = row("SELECT * FROM game WHERE slug=?", slug); return game(r) if r else None


def tags():
    """tags.json is the source of truth for the genre menus, and can be edited by hand."""
    p = os.path.join(DATA, "tags.json")
    try:
        with open(p, encoding="utf-8") as f: t = json.load(f)
        if isinstance(t.get("genres"), list) and isinstance(t.get("subs"), list): return t
    except (OSError, ValueError, AttributeError): pass
    if not os.path.exists(p): save_tags(TAGS)
    return json.loads(json.dumps(TAGS))
def save_tags(t):
    p = os.path.join(DATA, "tags.json"); os.makedirs(DATA, exist_ok=True)
    with open(p + ".tmp", "w", encoding="utf-8") as f: json.dump(t, f, indent=1, ensure_ascii=False)
    os.replace(p + ".tmp", p)


def backup(keep=14):
    d = os.path.join(DATA, "backups"); os.makedirs(d, exist_ok=True)
    p = os.path.join(d, time.strftime("arcade-%Y-%m-%d.db"))
    if os.path.exists(p): return
    out = sqlite3.connect(p + ".tmp"); conn().backup(out); out.close(); os.replace(p + ".tmp", p)
    for old in sorted(f for f in os.listdir(d) if f.endswith(".db"))[:-keep]: os.remove(os.path.join(d, old))
