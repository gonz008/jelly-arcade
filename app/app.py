"""Jelly Arcade. Two small web servers in one process:
  8585  the arcade and its manager
  8586  the game files, on their own origin so a downloaded game can't act as the manager"""
import hmac, ipaddress, json, math, os, re, secrets, threading, time
from datetime import date, datetime
from functools import wraps
from urllib.parse import quote, urlparse
from flask import Flask, abort, flash, jsonify, make_response, redirect, render_template, request, send_from_directory, session, url_for
import db, rotation, scanner

PORT, GAMES_PORT = int(os.environ.get("PORT", 8585)), int(os.environ.get("GAMES_PORT", 8586))
GAMES_URL = os.environ.get("GAMES_URL", "").rstrip("/")
NAME = os.environ.get("ARCADE_NAME", "").strip()[:40] or "Jelly Arcade"
ADMIN_USERS = {u.strip().lower() for u in os.environ.get("ADMIN_USERS", "").split(",") if u.strip()}
PROXIES = [ipaddress.ip_network(p.strip(), strict=False) for p in os.environ.get("TRUSTED_PROXIES", "").split(",") if p.strip()]
HERE = os.path.dirname(os.path.abspath(__file__))
IMG = {"png": b"\x89PNG", "jpg": b"\xff\xd8\xff", "webp": b"RIFF"}
METRIC = {"none": ("No scores", ""), "score": ("Score", ""), "points": ("Points", ""), "wins": ("Wins", " wins"), "waves": ("Waves", " waves"), "progression": ("Progress", "%"),
          "time": ("Best time", ""), "completion_time": ("Best time", ""), "guesses": ("Fewest guesses", " guesses"), "moves": ("Fewest moves", " moves")}
DEVICE = {"touch": "Touch only", "both": "Touch or keyboard", "desktop-only": "Keyboard only"}
STATE = {"hidden": "Hidden", "waiting": "Waiting", "shown": "Shown"}


def secret_file(name, make):
    p = os.path.join(db.DATA, name); os.makedirs(db.DATA, exist_ok=True)
    if not os.path.exists(p):
        with open(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f: f.write(make())
    with open(p) as f: return f.read().strip()


app = Flask(__name__)
app.config.update(MAX_CONTENT_LENGTH=5 * 1024 * 1024, SESSION_COOKIE_NAME="arcade_admin", SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
app.jinja_env.trim_blocks = app.jinja_env.lstrip_blocks = True


# ---------- helpers ----------
def fmt(metric, v):
    if v is None: return ""
    if metric in ("time", "completion_time"):
        s = int(v); return f"{s // 3600}:{s % 3600 // 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60}:{s % 60:02}"
    return (f"{int(v):,}" if float(v).is_integer() else f"{v:,.2f}") + METRIC.get(metric, ("", ""))[1]


def players(g): return "Solo" if g["max_p"] == 1 else (f"{g['min_p']} players" if g["min_p"] == g["max_p"] else f"{g['min_p']}–{g['max_p']} players")
def day(d): return f"{d:%b} {d.day}"
def ago(ts):
    n = (date.today() - date.fromtimestamp(ts)).days
    return "today" if n <= 0 else "yesterday" if n == 1 else f"{n} days ago"


def board(g, n=10):
    """Best score per player."""
    low = g["metric"] in scanner.LOWER_IS_BETTER
    return db.rows(f"SELECT MIN(player) player, {'MIN' if low else 'MAX'}(value) value, ts FROM score WHERE slug=? GROUP BY player COLLATE NOCASE ORDER BY value {'ASC' if low else 'DESC'}, ts LIMIT ?", g["slug"], n)


def thumb_url(g):
    for e in IMG:
        p = os.path.join(db.DATA, "thumbs", f"{g['slug']}.{e}")
        if os.path.isfile(p): return url_for("thumb", slug=g["slug"], v=int(os.path.getmtime(p)))
    return url_for("thumb", slug=g["slug"]) if g["thumb"] and not g["missing"] else None


def from_proxy():
    try: return any(ipaddress.ip_address(request.remote_addr) in n for n in PROXIES)
    except ValueError: return False
def is_admin():
    if session.get("admin"): return True
    return bool(ADMIN_USERS) and from_proxy() and request.headers.get("Remote-User", "").lower() in ADMIN_USERS
def games_url():
    if GAMES_URL: return GAMES_URL
    host = urlparse("//" + request.host).hostname or "localhost"
    return f"{request.scheme}://{'[' + host + ']' if ':' in host else host}:{GAMES_PORT}"
def game_src(g):
    """Where the iframe points. embed_path is joined onto the games origin, so a
    game served by another container stays on that one origin and the arcade page
    cannot be made to embed anything off this machine."""
    if g["embed_path"]: return games_url() + g["embed_path"]
    return f"{games_url()}/{g['slug']}/{quote(g['entry'])}"


def same_origin():
    o = request.headers.get("Origin"); return o is None or urlparse(o).netloc == request.host


def admin(f):
    @wraps(f)
    def w(*a, **k):
        if not is_admin(): return redirect(url_for("login", next=request.path))
        if request.method == "POST" and not (same_origin() and session.get("csrf") and hmac.compare_digest(request.form.get("csrf", "").encode(), session["csrf"].encode())): abort(400, "This page was open too long. Go back, reload it and try again.")
        return f(*a, **k)
    return w


@app.context_processor
def ctx():
    def csrf():
        if "csrf" not in session: session["csrf"] = secrets.token_urlsafe(24)
        return session["csrf"]
    return dict(arcade_name=NAME, csrf=csrf, fmt=fmt, players=players, day=day, ago=ago, thumb_url=thumb_url, METRIC=METRIC, DEVICE=DEVICE, STATE=STATE, problems=scanner.problems, is_admin=is_admin(), now=datetime.now)


@app.after_request
def headers(r):
    r.headers.setdefault("X-Content-Type-Options", "nosniff"); r.headers.setdefault("Referrer-Policy", "same-origin")
    if request.path.startswith("/admin"): r.headers["X-Frame-Options"] = "DENY"; r.headers["Cache-Control"] = "no-store"
    return r


@app.errorhandler(400)
@app.errorhandler(404)
@app.errorhandler(413)
def oops(e):
    text = {404: "That page or game isn't here.", 413: "That file is too big. Pictures can be up to 5 MB."}.get(e.code, e.description)
    return (jsonify(error=text), e.code) if request.path.startswith("/api") else (render_template("message.html", text=text), e.code)


# ---------- family pages ----------
def arcade():
    gs = {g["slug"]: g for g in db.games("state='shown' AND missing=0") if not scanner.problems(g)[0]}
    cur = rotation.live(); star = [(s["letter"], gs[s["slug"]]) for s in cur["slots"] if s["slug"] in gs] if cur else []
    st = [gs[r["slug"]] for r in db.rows("SELECT slug FROM staple ORDER BY since") if r["slug"] in gs]
    for g in gs.values():
        b = board(g, 1) if g["metric"] != "none" else []
        g["best"], g["new"] = (b[0] if b else None), bool(g["shown_at"] and time.time() - g["shown_at"] < 14 * 86400)
    return gs, cur, star, st


@app.get("/")
def home():
    gs, cur, star, st = arcade()
    shelves = [(label, [g for g in gs.values() if g["genre"] == slug]) for slug, label in db.tags()["genres"]]
    known = {s for s, _ in db.tags()["genres"]}; rest = [g for g in gs.values() if g["genre"] not in known]
    return render_template("home.html", games=gs, cur=cur, star=star, staples=st, shelves=[s for s in shelves if s[1]] + ([("More games", rest)] if rest else []))


@app.get("/widget")
def widget():
    _, cur, star, _ = arcade(); return render_template("widget.html", cur=cur, star=star)


@app.get("/api/arcade")
def api_arcade():
    gs, cur, star, st = arcade(); pub = lambda g: {"slug": g["slug"], "title": g["title"], "url": url_for("play", slug=g["slug"], _external=True), "players": players(g)}
    return jsonify(starred=[pub(g) for _, g in star], until=cur["end"].isoformat() if cur else None, staples=[pub(g) for g in st], games=[pub(g) for g in gs.values()])


@app.get("/game/<slug>")
def play(slug):
    g = db.one(slug)
    if not g or not (g["entry"] or g["embed_path"]) or g["missing"] or (g["state"] != "shown" and not is_admin()): abort(404)
    who = [r["p"] for r in db.rows("SELECT MIN(player) p FROM score GROUP BY player COLLATE NOCASE ORDER BY MAX(ts) DESC LIMIT 8")]
    return render_template("game.html", g=g, src=game_src(g), origin=games_url(), board=board(g), who=who)


@app.get("/thumb/<slug>")
def thumb(slug):
    g = db.one(slug) or abort(404); d = os.path.join(db.DATA, "thumbs")
    f = next((f"{slug}.{e}" for e in IMG if os.path.isfile(os.path.join(d, f"{slug}.{e}"))), None)
    if not f:
        d, f = os.path.join(scanner.LIB, g["folder"]), g["thumb"]
        if not f or not scanner.inside(d, os.path.join(d, f)): abort(404)
    r = make_response(send_from_directory(d, f, max_age=86400)); r.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
    return r


# ---------- scores and plays ----------
recent = {}
def too_fast(key, limit, secs):
    t = time.time(); recent[key] = [x for x in recent.get(key, []) if t - x < secs]; recent[key].append(t)
    if len(recent) > 5000: recent.clear()
    return len(recent.get(key, [])) > limit
def body():
    if not same_origin() or not request.is_json: abort(400, "Scores have to come from the arcade page.")
    b = request.get_json(silent=True)
    if not isinstance(b, dict): abort(400, "That score couldn't be read.")
    g = db.one(str(b.get("slug", "")));
    if not g or g["missing"]: abort(404)
    name = re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f<>]", "", str(b.get("player") or ""))).strip()[:20]
    return b, g, name


@app.post("/api/scores")
def post_score():
    b, g, name = body(); v = b.get("value")
    if g["metric"] == "none": abort(400, "This game doesn't keep scores.")
    if not name: abort(400, "Add a name first.")
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0: abort(400, "That score isn't a number.")
    if g["cap"] and v > g["cap"]: abort(400, f"That's over this game's limit of {fmt(g['metric'], g['cap'])}, so it wasn't saved.")
    if too_fast(("score", request.remote_addr), 30, 60): abort(400, "Too many scores at once. Wait a minute.")
    db.run("INSERT INTO score(slug,player,value,ts) VALUES(?,?,?,?)", g["slug"], name, v, time.time())
    full = board(g, 9999); rank = next(i for i, r in enumerate(full, 1) if r["player"].lower() == name.lower())
    return jsonify(rank=rank, best=full[rank - 1]["value"] == v, board=[{"player": r["player"], "value": fmt(g["metric"], r["value"])} for r in full[:10]])


@app.post("/api/plays")
def post_play():
    _, g, name = body(); name = name or "Guest"
    if not db.row("SELECT 1 FROM play WHERE slug=? AND player=? COLLATE NOCASE AND ts>?", g["slug"], name, time.time() - 600) and not too_fast(("play", request.remote_addr), 60, 600):
        db.run("INSERT INTO play(slug,player,ts) VALUES(?,?,?)", g["slug"], name, time.time())
    return jsonify(ok=True)


# ---------- manager ----------
@app.route("/admin/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        if not same_origin(): abort(400, "Sign in from the arcade page.")
        if too_fast(("login", request.remote_addr), 8, 300): flash("Too many tries. Wait five minutes.", "bad")
        elif hmac.compare_digest(request.form.get("password", "").encode(), password().encode()):
            session.clear(); session["admin"] = True; session.permanent = True
            n = request.args.get("next", ""); return redirect(n if re.fullmatch(r"/admin[\w/.-]*", n) else url_for("manage"))
        else: flash("That password didn't match.", "bad")
    return render_template("login.html")


def password(): return os.environ.get("ADMIN_PASSWORD") or secret_file("admin-password.txt", lambda: secrets.token_urlsafe(9))
def back(): return redirect(request.referrer if request.referrer and urlparse(request.referrer).netloc == request.host else url_for("manage"))


@app.post("/admin/logout")
@admin
def logout(): session.clear(); return redirect(url_for("home"))


@app.get("/admin")
@admin
def manage():
    gs = db.games(); st = {r["slug"] for r in db.rows("SELECT slug FROM staple")}; cur = rotation.live()
    star = {s["slug"]: s["letter"] for s in cur["slots"] if s["slug"]} if cur else {}
    plays = {r["slug"]: r["n"] for r in db.rows("SELECT slug,COUNT(*) n FROM play GROUP BY slug")}
    groups = [("Needs attention", "These can't be shown until the red items are fixed.", [g for g in gs if scanner.problems(g)[0]])]
    for k, t in (("shown", "The family can play these."), ("waiting", "Ready, and in line to arrive in a future rotation."), ("hidden", "Only you can see these. They never arrive by themselves.")):
        groups.append((STATE[k], t, [g for g in gs if g["state"] == k and not scanner.problems(g)[0]]))
    return render_template("manage.html", groups=groups, staples=st, star=star, plays=plays, last=db.get("last_scan"), genres=dict(db.tags()["genres"]), page="manage")


@app.post("/admin/scan")
@admin
def do_scan():
    r = scanner.scan()
    if r.get("error"): flash(r["error"], "bad")
    else:
        parts = [f"{len(r[k])} {w}" for k, w in (("new", "new"), ("back", "back"), ("missing", "missing")) if r[k]]
        flash("Scan done: " + (", ".join(parts) if parts else "nothing changed") + ".", "ok")
    return redirect(url_for("manage"))


def set_state(slugs, to):
    done = 0
    for s in slugs:
        g = db.one(s)
        if not g or to not in STATE or g["state"] == to or (to != "hidden" and scanner.problems(g)[0]): continue
        db.run("UPDATE game SET state=?,shown_at=? WHERE slug=?", to, time.time() if to == "shown" else None, s)
        if to != "shown":
            db.run("DELETE FROM staple WHERE slug=?", s); cur = rotation.live()
            if to == "hidden": db.run("DELETE FROM pin WHERE slug=?", s)
            if cur and any(x["slug"] == s for x in cur["slots"]):
                for x in cur["slots"]:
                    if x["slug"] == s: x.update(slug=None, why="you took it off the arcade")
                save_live(cur)
        db.log("games", f"{g['title']}: {STATE[g['state']].lower()} → {to}"); done += 1
    rotation.advance(); return done
def save_live(cur): db.run("UPDATE rotation SET end=?,detail=? WHERE idx=?", cur["end"].isoformat(), json.dumps({k: v for k, v in cur.items() if k not in ("idx", "start", "end")}), cur["idx"])


@app.post("/admin/state")
@admin
def state():
    slugs, to = request.form.getlist("slug"), request.form.get("to", ""); n = set_state(slugs, to)
    if n > 1: flash(f"{n} games are now {to}.", "ok")
    elif not n and slugs: flash("Nothing changed. A game needs a genre and a device before it can be shown.", "bad")
    return back()


@app.route("/admin/game/<slug>", methods=["GET", "POST"])
@admin
def edit(slug):
    g = db.one(slug) or abort(404); t = db.tags()
    if request.method == "POST":
        f = request.form
        def num(k, lo, hi, d):
            try: return max(lo, min(hi, int(f.get(k, d))))
            except ValueError: return d
        lo = num("min_p", 1, 99, g["min_p"]); hi = max(lo, num("max_p", 1, 99, g["max_p"]))
        try: cap = float(f.get("cap") or 0); cap = cap if math.isfinite(cap) and cap > 0 else None
        except ValueError: cap = g["cap"]
        v = {"title": f.get("title", "").strip()[:80] or g["title"], "description": f.get("description", "").strip()[:400], "genre": f.get("genre", ""),
             "subs": [s for s in f.getlist("subs") if s in dict(t["subs"])], "min_p": lo, "max_p": hi, "platform": f.get("platform", ""), "metric": f.get("metric", "none"), "cap": cap}
        if v["genre"] not in dict(t["genres"]): v["genre"] = ""
        if v["platform"] not in scanner.PLATFORMS: v["platform"] = ""
        if v["metric"] not in scanner.METRICS: v["metric"] = "none"
        changed = [k for k in v if v[k] != g[k]]
        if changed:
            sets = {k: json.dumps(v[k]) if k == "subs" else v[k] for k in changed}; sets["edited"] = json.dumps(sorted(set(g["edited"]) | set(changed)))
            db.run(f"UPDATE game SET {','.join(k + '=?' for k in sets)} WHERE slug=?", *sets.values(), slug); db.log("games", f"Edited {v['title']}: {', '.join(changed).replace('_p', ' players')}")
        up = request.files.get("picture")
        if up and up.filename:
            data = up.read(); ext = next((e for e, m in IMG.items() if data.startswith(m) and (e != "webp" or data[8:12] == b"WEBP")), None)
            if not ext: flash("That picture wasn't saved. Use a PNG, JPG or WebP file.", "bad"); return redirect(url_for("edit", slug=slug))
            drop_thumb(slug); os.makedirs(os.path.join(db.DATA, "thumbs"), exist_ok=True)
            with open(os.path.join(db.DATA, "thumbs", f"{slug}.{ext}"), "wb") as h: h.write(data)
        elif f.get("drop_picture"): drop_thumb(slug)
        if f.get("to") in STATE: set_state([slug], f["to"])
        g = db.one(slug); stop = scanner.problems(g)[0]
        flash(f"Saved {g['title']}." + (f" It still {'and '.join(stop)}." if stop and stop[0].startswith("needs") else ""), "ok"); return redirect(url_for("edit", slug=slug))
    sc = db.rows("SELECT * FROM score WHERE slug=? ORDER BY ts DESC LIMIT 30", slug)
    return render_template("edit.html", g=g, tags=t, scores=sc, page="manage", uploaded=any(os.path.isfile(os.path.join(db.DATA, "thumbs", f"{slug}.{e}")) for e in IMG))


def drop_thumb(slug):
    for e in IMG:
        p = os.path.join(db.DATA, "thumbs", f"{slug}.{e}")
        if os.path.isfile(p): os.remove(p)


@app.post("/admin/score/<int:sid>/delete")
@admin
def del_score(sid):
    r = db.row("SELECT * FROM score WHERE id=?", sid) or abort(404); db.run("DELETE FROM score WHERE id=?", sid)
    db.log("scores", f"Removed {r['player']}'s score of {r['value']:g} on {r['slug']}"); flash("Score removed.", "ok"); return back()


@app.route("/admin/schedule", methods=["GET", "POST"])
@admin
def schedule():
    cur = rotation.live()
    if request.method == "POST":
        do, f = request.form.get("do"), request.form
        if do == "rotate": flash("New rotation started." if rotation.advance(force=True) else "Show at least one game first.", "ok")
        elif do == "end" and cur:
            try: d = date.fromisoformat(f.get("end", ""))
            except ValueError: d = None
            if d and d > date.today(): cur["end"] = d; save_live(cur); db.log("rotation", f"This rotation now ends {day(d)}"); flash(f"This rotation now ends {day(d)}.", "ok")
            else: flash("Pick a date after today.", "bad")
        elif do == "swap" and cur:
            g = db.one(f.get("slug", ""))
            slot = next((s for s in cur["slots"] if s["letter"] == f.get("letter")), None)
            if slot and g and g["state"] == "shown" and not scanner.problems(g)[0] and not db.row("SELECT 1 FROM staple WHERE slug=?", g["slug"]) and g["slug"] not in [s["slug"] for s in cur["slots"]]:
                slot.update(slug=g["slug"], why="picked by hand"); save_live(cur); db.run("UPDATE game SET last_star=? WHERE slug=?", cur["idx"], g["slug"]); db.log("rotation", f"{g['title']} is now starred in slot {slot['letter']}")
        elif do == "pin" and cur:
            try: i = int(f.get("idx", 0))
            except ValueError: i = 0
            l, s = f.get("letter", ""), f.get("slug", "")
            if i > cur["idx"] and re.fullmatch("[A-F]", l):
                db.run("DELETE FROM pin WHERE idx=? AND (letter=? OR slug=?)", i, l, s)
                if db.one(s): db.run("INSERT INTO pin VALUES(?,?,?)", i, l, s)
        elif do == "release" and cur: cur["limbo"] = []; save_live(cur); db.log("rotation", "Released every game that was sitting out"); flash("Those games are back in line.", "ok")
        elif do == "staple":
            g = db.one(f.get("slug", ""))
            if g and g["state"] == "shown":
                db.run("INSERT OR IGNORE INTO staple VALUES(?,?,?)", g["slug"], time.time(), "added by hand"); db.log("staple", f"{g['title']} added to the staples by hand")
        elif do == "unstaple":
            db.run("DELETE FROM staple WHERE slug=?", f.get("slug", "")); db.log("staple", f"{(db.one(f.get('slug', '')) or {}).get('title', 'A game')} removed from the staples by hand")
        return redirect(url_for("schedule"))
    G = {g["slug"]: g for g in db.games()}; more = 12 if request.args.get("n") == "12" else 6
    pins = {(r["idx"], r["letter"]): r["slug"] for r in db.rows("SELECT * FROM pin")}
    past = [(r["start"], r["end"], json.loads(r["detail"])) for r in db.rows("SELECT * FROM rotation ORDER BY idx DESC LIMIT 12 OFFSET 1")]
    return render_template("schedule.html", cur=cur, plan=rotation.project(more), G=G, pins=pins, mode=rotation.settings()["mode"], limbo=cur.get("limbo", []) if cur and rotation.settings()["limbo"] == "manual" and rotation.settings()["mode"] == "advanced" else [], staples=db.rows("SELECT * FROM staple ORDER BY since"), past=past, more=more, page="schedule",
                           free=[g for g in G.values() if g["state"] != "hidden" and not scanner.problems(g)[0] and not db.row("SELECT 1 FROM staple WHERE slug=?", g["slug"])], dates=date.fromisoformat)


@app.route("/admin/rules", methods=["GET", "POST"])
@admin
def rules():
    cfg, draft = rotation.settings(), False
    if request.method == "POST":
        f = request.form
        raw = {k: f.get(k) for k in ("unit", "len", "stars", "intake_min", "intake_max", "solo_every", "multi_every", "staple_cap", "placement", "wait_n", "cycle", "pct", "rest", "debut", "only_new", "retire", *rotation.CHOICES)}
        raw["slots"] = [{"players": f.get(f"s{i}_players"), "min": f.get(f"s{i}_min") or 0, "max": f.get(f"s{i}_max") or 0, "control": f.get(f"s{i}_control"), "genres": f.getlist(f"s{i}_genres"), "subs": f.getlist(f"s{i}_subs"), "every": f.get(f"s{i}_every") or 0} for i in range(6)]
        new = rotation.clean(raw)
        if f.get("do") == "save":
            db.put("settings", new); db.log("rules", "Rotation rules saved"); flash("Rules saved. They apply from the next rotation.", "ok"); return redirect(url_for("rules"))
        cfg, draft = new, new != cfg
    ready = [g for g in db.games() if not scanner.problems(g)[0]]
    fits = [[g["title"] for g in ready if rotation.matches(o, g)] for o in cfg["slots"]]
    slots = cfg["slots"] + [dict(rotation.SLOT) for _ in range(6 - len(cfg["slots"]))]
    return render_template("rules.html", c=cfg, slots=slots, fits=fits, total=len(ready), draft=draft, plan=rotation.project(6, cfg), G={g["slug"]: g for g in db.games()}, tags=db.tags(), placements=rotation.PLACEMENTS, C=rotation.CHOICES, letters=rotation.letters(6), page="rules")


@app.route("/admin/tags", methods=["GET", "POST"])
@admin
def tags():
    t = db.tags()
    if request.method == "POST":
        kind, do, slug, label = request.form.get("kind"), request.form.get("do"), request.form.get("slug", ""), request.form.get("label", "").strip()[:40]
        if kind not in ("genres", "subs"): abort(400, "Unknown tag list.")
        L = t[kind]; hit = next((x for x in L if x[0] == slug), None)
        if do == "add" and label and scanner.slugify(label) not in dict(L): L.append([scanner.slugify(label), label]); db.log("tags", f"Added {label}")
        elif do == "rename" and hit and label: db.log("tags", f"Renamed {hit[1]} to {label}"); hit[1] = label
        elif do == "remove" and hit:
            L.remove(hit); n = 0
            for g in db.games():
                if kind == "genres" and g["genre"] == slug: db.run("UPDATE game SET genre='' WHERE slug=?", g["slug"]); n += 1
                if kind == "subs" and slug in g["subs"]: db.run("UPDATE game SET subs=? WHERE slug=?", json.dumps([x for x in g["subs"] if x != slug]), g["slug"]); n += 1
            db.log("tags", f"Removed {hit[1]} from {n} game{'s' if n != 1 else ''}")
        db.save_tags(t); return redirect(url_for("tags"))
    use = {}
    for g in db.games():
        for x in [("genres", g["genre"])] + [("subs", s) for s in g["subs"]]: use[x] = use.get(x, 0) + 1
    return render_template("tags.html", t=t, use=use, page="tags")


@app.get("/admin/log")
@admin
def logs(): return render_template("log.html", rows=db.rows("SELECT * FROM event ORDER BY id DESC LIMIT 300"), page="log", dt=datetime.fromtimestamp)


@app.get("/healthz")
def health(): db.row("SELECT 1"); return "ok"


# ---------- the game-file server ----------
files = Flask("files", static_folder=None)


@files.get("/arcade.js")
def hook(): return send_from_directory(os.path.join(HERE, "static"), "arcade.js", max_age=300)


@files.get("/<slug>/", defaults={"path": ""})
@files.get("/<slug>/<path:path>")
def game_file(slug, path):
    g = db.one(slug)
    if not g or g["missing"] or any(p.startswith(".") for p in path.split("/")): abort(404)
    d = os.path.join(scanner.LIB, g["folder"])
    if not path: return redirect(f"/{slug}/{quote(g['entry'])}") if g["entry"] else abort(404)
    p = os.path.join(d, path)
    if os.path.isdir(p): path = path.rstrip("/") + "/index.html"; p = os.path.join(d, path)
    if not scanner.inside(d, p): abort(404)
    r = send_from_directory(d, path, max_age=0); r.headers["X-Content-Type-Options"] = "nosniff"; return r


# ---------- startup ----------
def ticker():
    """Every minute: start a due rotation. Every 15 minutes: rescan. Daily: back up the database."""
    n = 0
    while True:
        try:
            rotation.advance()
            if n % 15 == 0: scanner.scan(); db.backup()
        except Exception as e: print("background task failed:", repr(e), flush=True)
        n += 1; time.sleep(60)


def setup():
    app.secret_key = secret_file("session-key.txt", lambda: secrets.token_hex(32)); password(); db.conn()


if __name__ == "__main__":
    from waitress import create_server
    os.umask(0o002); setup()
    r = scanner.scan(); print("scan:", r.get("error") or {k: len(v) for k, v in r.items()}, flush=True)
    if not os.environ.get("ADMIN_PASSWORD"): print("Manager password is in the data folder: admin-password.txt", flush=True)
    threading.Thread(target=ticker, daemon=True).start()
    g = create_server(files, host="0.0.0.0", port=GAMES_PORT, threads=8, ident=None); threading.Thread(target=g.run, daemon=True).start()
    print(f"Arcade on {PORT}, game files on {GAMES_PORT}", flush=True)
    create_server(app, host="0.0.0.0", port=PORT, threads=8, ident=None).run()
