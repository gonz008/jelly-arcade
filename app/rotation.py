"""The rotation engine.

step() is a pure function: same state in, same rotation out. The Schedule page and the live arcade both
use it, so what the schedule shows is what will happen unless plays, games or rules change first.

Order for filling the stars: games you picked by hand, then slot preferences, then everyone else.
Within that, never-starred games go first, then whichever was starred longest ago."""
import copy, hashlib, json, math, random, time
from datetime import date, timedelta
import db, scanner

DEFAULTS = {"unit": "weeks", "len": 2, "stars": 2, "intake_min": 0, "intake_max": 1, "solo_every": 3, "multi_every": 4,
            "staple_cap": 6, "placement": "sequential", "slots": [],
            # advanced only; simple() replaces all of these
            "mode": "advanced", "order": "turn", "debut": False, "new_star": "now", "wait_n": 1, "only_new": False, "limbo": "off", "spare": "fill", "cycle": 0,
            "promote": "players", "pct": 33, "picker": "total", "window": "since", "cap_pick": "least", "rest": 0, "retire": False}
SLOT = {"players": "any", "min": 0, "max": 0, "control": "any", "genres": [], "subs": [], "every": 0}
CHOICES = {"mode": {"simple": "Simple", "advanced": "Advanced"},
           "order": {"turn": "whoever has waited longest", "random": "at random"},
           "new_star": {"now": "straight away", "wait": "after waiting", "last": "after every current game has had a star"},
           "limbo": {"off": "goes to the back of the line", "auto": "sits out until every other game has had a turn", "manual": "sits out until I release it"},
           "spare": {"fill": "fill it with any other shown game", "hold": "keep the game that was there", "empty": "leave it empty"},
           "promote": {"off": "Never", "players": "On a schedule, for solo and multiplayer", "slots": "On a schedule, per slot", "percent": "A share of the stars, every rotation"},
           "picker": {"total": "most plays", "unique": "most different players", "random": "at random"},
           "window": {"since": "games starred since the last promotion", "all": "every game ever starred"},
           "cap_pick": {"least": "with the fewest plays", "unique": "with the fewest different players", "average": "with the lowest mix of both", "oldest": "that has been one the longest", "random": "picked at random"}}
PLACEMENTS = {"sequential": "the next slot in turn", "random": "a random slot", "lowest": "the slot with the fewest games", "highest": "the slot with the most games"}
letters = lambda n: [chr(65 + i) for i in range(n)]


def add(d, unit, n):
    if unit == "days": return d + timedelta(days=n)
    if unit == "weeks": return d + timedelta(weeks=n)
    m = d.month - 1 + n; y, m = d.year + m // 12, m % 12 + 1
    last = (date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1)).day
    return date(y, m, min(d.day, last))


def clean(raw):
    """Any dict in, valid settings out. A preference used by one slot is locked out of later slots."""
    def num(k, lo, hi, src=raw, default=None):
        try: return max(lo, min(hi, int(src.get(k))))
        except (TypeError, ValueError): return DEFAULTS.get(k, default) if default is None else default
    s = {"unit": raw.get("unit") if raw.get("unit") in ("days", "weeks", "months") else "weeks",
         "len": num("len", 1, 60), "stars": num("stars", 1, 6), "intake_min": num("intake_min", 0, 10), "intake_max": num("intake_max", 0, 10),
         "solo_every": num("solo_every", 0, 52), "multi_every": num("multi_every", 0, 52), "staple_cap": num("staple_cap", 0, 50),
         "placement": raw.get("placement") if raw.get("placement") in PLACEMENTS else "sequential", "slots": [],
         "wait_n": num("wait_n", 1, 20), "cycle": num("cycle", 0, 52), "pct": num("pct", 1, 100), "rest": num("rest", 0, 20), **{k: bool(raw.get(k)) for k in ("debut", "only_new", "retire")},
         **{k: raw.get(k) if raw.get(k) in c else DEFAULTS[k] for k, c in CHOICES.items()}}
    s["intake_max"] = max(s["intake_min"], s["intake_max"])
    used, src = {"players": set(), "control": set(), "genres": set(), "subs": set()}, raw.get("slots") or []
    for i in range(s["stars"]):
        r = src[i] if i < len(src) and isinstance(src[i], dict) else {}
        o = copy.deepcopy(SLOT)
        for k, ok in (("players", ("single", "multi")), ("control", ("touch", "keyboard"))):
            if r.get(k) in ok and r[k] not in used[k]: o[k] = r[k]; used[k].add(r[k])
        if o["players"] == "multi":      # a multiplayer range can never dip below 2, or solo games would match
            lo, hi = num("min", 0, 99, r, 0), num("max", 0, 99, r, 0)
            o["min"] = max(2, lo) if lo else 0; o["max"] = max(2, hi, o["min"]) if hi else 0
        for k in ("genres", "subs"):
            o[k] = [v for v in dict.fromkeys(r.get(k) or []) if isinstance(v, str) and v not in used[k]]; used[k].update(o[k])
        o["every"] = num("every", 0, 52, r, 0); s["slots"].append(o)
    return s


def simple(cfg):
    """What the engine runs. In simple mode the advanced choices are kept in storage but ignored:
    waiting games all come out, stars go by turn, nothing is promoted and existing staples stay put."""
    if cfg["mode"] != "simple": return cfg
    return {**DEFAULTS, **{k: cfg[k] for k in ("mode", "unit", "len", "stars")}, "intake_min": 999, "intake_max": 999, "promote": "off", "staple_cap": 0, "slots": [copy.deepcopy(SLOT) for _ in range(cfg["stars"])]}


def settings(): return clean(db.get("settings", DEFAULTS))
def has_pref(o): return o["players"] != "any" or o["control"] != "any" or bool(o["genres"]) or bool(o["subs"])
def matches(o, g):
    if o["players"] == "single" and g["max_p"] != 1: return False
    if o["players"] == "multi" and not (g["max_p"] >= 2 and g["max_p"] >= (o["min"] or 2) and g["min_p"] <= (o["max"] or 999)): return False
    if o["control"] == "touch" and g["platform"] == "desktop-only": return False
    if o["control"] == "keyboard" and g["platform"] == "touch": return False
    return (not o["genres"] or g["genre"] in o["genres"]) and (not o["subs"] or bool(set(o["subs"]) & set(g["subs"])))


def load_state():
    gs = {g["slug"]: g for g in db.games() if not scanner.problems(g)[0]}
    hist = [(r["idx"], json.loads(r["detail"])) for r in db.rows("SELECT * FROM rotation ORDER BY idx")]
    placed, came, left = {}, {}, {}
    for i, d in hist:
        for x in d["arrived"]: came[x] = i
        for x in d["demoted"]: left[x["slug"]] = i
    for _, d in hist:
        for s in d["slots"]:
            if s["slug"]: placed[s["letter"]] = placed.get(s["letter"], 0) + 1
    return {"games": gs, "shown": {s for s, g in gs.items() if g["state"] == "shown"}, "waiting": {s for s, g in gs.items() if g["state"] == "waiting"},
            "staples": {r["slug"]: r["since"] for r in db.rows("SELECT * FROM staple") if r["slug"] in gs}, "last": {s: g["last_star"] for s, g in gs.items() if g["last_star"] is not None},
            "starred": {i: {s["letter"]: s["slug"] for s in d["slots"] if s["slug"]} for i, d in hist}, "placed": placed,
            "seq": hist[-1][1].get("seq", -1) if hist else -1, "plays": [(r["slug"], r["ts"], r["player"].lower()) for r in db.rows("SELECT slug,ts,player FROM play")], "came": came, "left": left, "limbo": set(hist[-1][1].get("limbo", [])) if hist else set(), "starts": {r["idx"]: date.fromisoformat(r["start"]) for r in db.rows("SELECT idx,start FROM rotation")},
            "pins": {(r["idx"], r["letter"]): r["slug"] for r in db.rows("SELECT * FROM pin")}, "seed": db.get("seed", 0)}


def played(st, since):
    """(plays, different players) per game from a date on."""
    t, n, u = time.mktime(since.timetuple()), {}, {}
    for s, ts, who in st["plays"]:
        if ts >= t: n[s] = n.get(s, 0) + 1; u.setdefault(s, set()).add(who)
    return n, {s: len(x) for s, x in u.items()}


def step(st, cfg, idx, start):
    """Close rotation idx-1 and build rotation idx. Changes st, returns what happened."""
    rng = random.Random(int(hashlib.sha256(f"{st['seed']}:{idx}".encode()).hexdigest()[:12], 16))
    G, out = st["games"], {"promoted": [], "demoted": [], "arrived": [], "slots": [], "notes": []}
    dice = {s: rng.random() for s in sorted(G)}; st["starts"][idx] = start

    starred_in = lambda a, letter=None: {x for i, slots in st["starred"].items() if a <= i < idx for l, x in slots.items() if letter in (None, l)}

    # 1. staples
    def promote(pool, k, first, why):
        pool = [s for s in pool if s in st["shown"] and s not in st["staples"] and not (cfg["retire"] and s in st["left"])]
        n, u = played(st, st["starts"].get(first, start) if cfg["window"] == "since" else date(2000, 1, 1))
        score = {"total": n, "unique": u, "random": {}}[cfg["picker"]]
        for w in sorted(pool, key=lambda s: (-score.get(s, 0), -dice[s]))[:k]:
            st["staples"][w] = time.mktime(start.timetuple()); out["promoted"].append({"slug": w, "why": why})
    how = {"total": "most played ", "unique": "played by the most people, ", "random": "random pick, "}[cfg["picker"]]
    def due(every): return every and idx > 1 and (idx - 1) % every == 0
    def span(every): return f"last {every} rotations" if every > 1 else "last rotation"
    def since(every): return max(1, idx - every) if cfg["window"] == "since" else 1
    if cfg["promote"] == "players":
        for multi, every, word in ((False, cfg["solo_every"], "solo"), (True, cfg["multi_every"], "multiplayer")):
            if due(every): promote({s for s in starred_in(since(every)) if s in G and (G[s]["max_p"] > 1) == multi}, 1, since(every), f"{how}{word} game of " + (f"the {span(every)}" if cfg["window"] == "since" else "all time"))
    elif cfg["promote"] == "slots":
        for l, o in zip(letters(cfg["stars"]), cfg["slots"]):
            if due(o["every"]): promote(starred_in(since(o["every"]), l), 1, since(o["every"]), f"{how}game in slot {l}, " + (span(o["every"]) if cfg["window"] == "since" else "all time"))
    elif cfg["promote"] == "percent" and idx > 1:
        promote(starred_in(since(1)), math.ceil(cfg["stars"] * cfg["pct"] / 100), since(1), f"{how}starred game, {cfg['pct']}% each rotation")
    fresh = {p["slug"] for p in out["promoted"]}
    while cfg["staple_cap"] and len(st["staples"]) > cfg["staple_cap"]:
        old = [s for s in st["staples"] if s not in fresh] or list(st["staples"])
        n, u = played(st, start - timedelta(days=90)); N, U = lambda s: n.get(s, 0), lambda s: u.get(s, 0)
        key, word = {"least": (N, "least played in 90 days"), "unique": (U, "fewest players in 90 days"), "average": (lambda s: N(s) + U(s), "least popular in 90 days"),
                     "oldest": (lambda s: 0, "a staple the longest"), "random": (lambda s: dice.get(s, 0), "random pick")}[cfg["cap_pick"]]
        v = min(old, key=lambda s: (key(s), st["staples"][s], s)); del st["staples"][v]; st["left"][v] = idx
        out["demoted"].append({"slug": v, "why": f"{word}, over the limit of {cfg['staple_cap']} staple{'s' if cfg['staple_cap'] > 1 else ''}"})

    # 2. arrivals from the waiting list
    if st["waiting"] and cfg["intake_max"]:
        line = sorted(st["waiting"], key=lambda s: dice[s]); n = rng.randint(cfg["intake_min"], cfg["intake_max"])
        if cfg["debut"]: n = min(n, cfg["stars"] - sum((idx, l) in st["pins"] for l in letters(cfg["stars"])))     # each arrives with its star, so never more than there are stars
        out["arrived"] = line[:max(0, n)]; st["waiting"] -= set(out["arrived"]); st["shown"] |= set(out["arrived"])
    for s in out["arrived"]: st["came"][s] = idx

    # 3. stars
    L, chosen, why = letters(cfg["stars"]), {}, {}
    ok = lambda s: s in st["shown"] and s not in st["staples"] and s not in chosen.values()
    for l in L:
        s = st["pins"].get((idx, l))
        if not s: continue
        if cfg["cycle"]: st["pins"].setdefault((idx + cfg["cycle"], l), s)
        if s in st["waiting"] and s not in chosen.values():
            st["shown"].add(s); st["waiting"].discard(s); out["arrived"].append(s); st["came"][s] = idx
        if ok(s): chosen[l] = s; why[l] = "picked by hand"
        else: out["notes"].append(f"{G[s]['title'] if s in G else s} was picked for {l} but " + ("is a staple" if s in st["staples"] else "can't be used") + ", so the slot was filled normally.")
    resting = {s for s, i in st["left"].items() if idx < i + cfg["rest"]}
    if not cfg["debut"]:
        if cfg["new_star"] == "wait": resting |= {s for s, i in st["came"].items() if s not in st["last"] and idx < i + cfg["wait_n"]}
        if cfg["new_star"] == "last": resting |= {s for s, i in st["came"].items() if s not in st["last"] and any(o not in st["last"] and st["came"].get(o, 0) < i for o in st["shown"] if o not in st["staples"])}
    turn = (lambda s: (s not in out["arrived"], dice[s])) if cfg["order"] == "random" else (lambda s: (not (cfg["debut"] and s in out["arrived"]), st["last"].get(s, -1), dice[s]))
    def line_up(): return sorted((s for s in st["shown"] if ok(s) and s not in resting and s not in st["limbo"] and not (cfg["only_new"] and s in st["last"])), key=turn)
    def place(queue):
        for s in queue:
            fits = [i for i, l in enumerate(L) if l not in chosen and has_pref(cfg["slots"][i]) and matches(cfg["slots"][i], G[s])]
            if not fits: continue
            n = len(L); count = lambda i: st["placed"].get(L[i], 0)
            i = {"lowest": lambda: min(fits, key=lambda i: (count(i), i)), "highest": lambda: min(fits, key=lambda i: (-count(i), i)),
                 "random": lambda: rng.choice(fits), "sequential": lambda: min(fits, key=lambda i: (i - st["seq"] - 1) % n)}[cfg["placement"]]()
            st["seq"] = i; chosen[L[i]] = s; why[L[i]] = "matches this slot"
        for l in L:
            s = next((s for s in queue if ok(s)), None) if l not in chosen else None
            if s: chosen[l] = s; why[l] = "first time starred" if s not in st["last"] else "random pick" if cfg["order"] == "random" else "starred longest ago"
    if cfg["debut"]: place([s for s in line_up() if s in out["arrived"]])     # a debut always gets its star
    place(line_up())
    if len(chosen) < len(L) and cfg["limbo"] == "auto" and st["limbo"]:
        st["limbo"] = set(); place(line_up())
    gaps = [l for l in L if l not in chosen]
    if gaps and cfg["spare"] == "hold":
        was = st["starred"].get(idx - 1, {})
        for l in gaps:
            if ok(was.get(l)): chosen[l] = was[l]; why[l] = "kept, nothing new to star"
    elif gaps and cfg["spare"] == "fill":
        rest = sorted((s for s in st["shown"] if ok(s) and s not in resting), key=turn)
        for l in gaps:
            s = next((s for s in rest if ok(s)), None)
            if s: chosen[l] = s; why[l] = "filling a spare slot"
    for l in L:
        s = chosen.get(l); out["slots"].append({"letter": l, "slug": s, "why": why.get(l, "no game left to star")})
        if s: st["last"][s] = idx; st["placed"][l] = st["placed"].get(l, 0) + 1
    st["starred"][idx] = dict(chosen); out["seq"] = st["seq"]
    if cfg["limbo"] != "off": st["limbo"] |= set(chosen.values()); out["limbo"] = sorted(st["limbo"])
    else: st["limbo"] = set()
    empty = len(L) - len(chosen)
    if empty:
        chosen_empty = cfg["spare"] != "fill" and any(ok(s) for s in st["shown"])
        out["notes"].append(f"{empty} star{'s' if empty > 1 else ''} empty" + (", as your rules ask." if chosen_empty else ", because the other games are sitting out." if any(ok(s) for s in st["shown"]) else ". Show more games, or lower the number of staples."))
    return out


def live():
    r = db.row("SELECT * FROM rotation ORDER BY idx DESC LIMIT 1")
    return {"idx": r["idx"], "start": date.fromisoformat(r["start"]), "end": date.fromisoformat(r["end"]), **json.loads(r["detail"])} if r else None


def names(xs, G): return ", ".join(G[x]["title"] if x in G else x for x in xs)


def advance(today=None, force=False):
    """Start the next rotation if it is due. Each rotation begins the day the last one ended, so dates never slide.
    After a long outage the missed rotations are skipped, not replayed."""
    today = today or date.today()
    with db.tx():
        cur, cfg = live(), simple(settings())
        if cur and today < cur["end"] and not force: return None
        if db.get("seed") is None: db.put("seed", random.SystemRandom().randrange(1 << 30))
        st = load_state()
        if not cur and not st["shown"]: return None          # nothing to star yet: wait for the first shown game
        idx = cur["idx"] + 1 if cur else 1
        start = today if force or not cur else cur["end"]
        if not cur and cfg["unit"] == "weeks": start = today - timedelta(days=today.weekday())
        if force and cur and cur["start"] == today:
            db.run("DELETE FROM rotation WHERE idx=?", cur["idx"]); idx = cur["idx"]     # re-roll a rotation that began today
            prev = {}
            for r in db.rows("SELECT * FROM rotation ORDER BY idx"):
                for s in json.loads(r["detail"])["slots"]:
                    if s["slug"]: prev[s["slug"]] = r["idx"]
            db.run("UPDATE game SET last_star=NULL")
            for s, i in prev.items(): db.run("UPDATE game SET last_star=? WHERE slug=?", i, s)
            db.put("seed", db.get("seed") + 1); st = load_state()
            st["came"].update({s: idx for s in cur["arrived"]}); st["left"].update({p["slug"]: idx for p in cur["demoted"]})
            now_on = {s["slug"] for s in cur["slots"] if s["slug"]}
            if len(st["shown"] - set(st["staples"]) - now_on) >= cfg["stars"]:
                for s in now_on: st["last"][s] = idx - 0.5
            # promotions already happened when this rotation first began
            cfg = {**cfg, "promote": "off", "intake_min": 0, "intake_max": 0}
        end = add(start, cfg["unit"], cfg["len"])
        while end <= today: start, end = end, add(end, cfg["unit"], cfg["len"])
        out, kept = step(st, cfg, idx, start), {}
        G = st["games"]
        if force and cur and cur["start"] == today: kept = {k: cur[k] for k in ("arrived", "promoted", "demoted")}     # a re-roll keeps what already happened today
        db.run("INSERT INTO rotation VALUES(?,?,?,?)", idx, start.isoformat(), end.isoformat(), json.dumps({**out, **{k: v + out[k] for k, v in kept.items()}}))
        for s in out["arrived"]: db.run("UPDATE game SET state='shown',shown_at=? WHERE slug=?", time.time(), s)
        for s in out["slots"]:
            if s["slug"]: db.run("UPDATE game SET last_star=? WHERE slug=?", idx, s["slug"])
        for p in out["promoted"]: db.run("INSERT OR REPLACE INTO staple VALUES(?,?,?)", p["slug"], time.mktime(start.timetuple()), p["why"])
        for p in out["demoted"]: db.run("DELETE FROM staple WHERE slug=?", p["slug"])
        if cfg["cycle"]:
            for p in db.rows("SELECT letter,slug FROM pin WHERE idx=?", idx): db.run("INSERT OR IGNORE INTO pin VALUES(?,?,?)", idx + cfg["cycle"], p["letter"], p["slug"])
        db.run("DELETE FROM pin WHERE idx<=?", idx)
        db.log("rotation", f"Rotation {idx} started: " + (names([s["slug"] for s in out["slots"] if s["slug"]], G) or "no games to star"))
        if out["arrived"]: db.log("rotation", "Arrived: " + names(out["arrived"], G))
        for p in out["promoted"]: db.log("staple", f"{names([p['slug']], G)} became a staple ({p['why']})")
        for p in out["demoted"]: db.log("staple", f"{names([p['slug']], G)} is no longer a staple ({p['why']})")
        return out


def project(n=6, cfg=None):
    cur, cfg = live(), simple(cfg or settings())
    if not cur: return []
    st, out, start = load_state(), [], cur["end"]
    for i in range(1, n + 1):
        end = add(start, cfg["unit"], cfg["len"])
        out.append({"idx": cur["idx"] + i, "start": start, "end": end, **step(st, cfg, cur["idx"] + i, start), "staples": sorted(st["staples"])}); start = end
    return out
