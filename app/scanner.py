"""Finds games in the library folder. Only ever reads it, so it can be mounted read-only."""
import json, os, re, time
import db

LIB = os.environ.get("LIBRARY_DIR", "/library")
BUILD_DIRS = ("", "dist", "build", "public", "docs", "www", "game", "src")
METRICS = ("none", "score", "points", "wins", "waves", "progression", "time", "completion_time", "guesses", "moves")
LOWER_IS_BETTER = {"time", "completion_time", "guesses", "moves"}
PLATFORMS = ("touch", "both", "desktop-only")
HOOK = re.compile(r"arcade\.js|arcade:score|/api/scores")
EMBED = re.compile(r"/ext/[A-Za-z0-9._~/-]{1,120}")


def clean_embed(v):
    """A path under /ext/ on the games origin, never a URL.

    The iframe src is built from this, so anything that could name another host
    has to be impossible rather than merely discouraged: a value that is not a
    plain /ext/ path is dropped, and the game is treated as having none."""
    if not isinstance(v, str): return ""
    v = v.strip()
    if ".." in v or "\\" in v or "//" in v[1:] or not EMBED.fullmatch(v): return ""
    return v if v.endswith("/") else v + "/"


def slugify(s): return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60] or "game"


def inside(root, path):
    root = os.path.realpath(root); return os.path.commonpath([root, os.path.realpath(path)]) == root


def find_entry(d, wanted=""):
    """manifest entry, else index.html, else the only .html file; also looks in usual build folders."""
    if wanted and isinstance(wanted, str) and inside(d, os.path.join(d, wanted)) and os.path.isfile(os.path.join(d, wanted)):
        return wanted.replace(os.sep, "/")
    for sub in BUILD_DIRS:
        p = os.path.join(d, sub)
        try: files = sorted(f for f in os.listdir(p) if f.lower().endswith((".html", ".htm")) and os.path.isfile(os.path.join(p, f)))
        except OSError: continue
        pick = next((f for f in files if f.lower() == "index.html"), files[0] if len(files) == 1 else None)
        if pick and inside(d, os.path.join(p, pick)): return f"{sub}/{pick}" if sub else pick
    return ""


def has_hook(d):
    budget = 300
    for base, dirs, files in os.walk(d):
        dirs[:] = [x for x in dirs if x not in ("node_modules", ".git")]
        for f in files:
            if not f.lower().endswith((".html", ".htm", ".js", ".mjs")): continue
            budget -= 1
            if budget < 0: return False
            try:
                with open(os.path.join(base, f), encoding="utf-8", errors="ignore") as h:
                    if HOOK.search(h.read(2_000_000)): return True
            except OSError: pass
    return False


def read_manifest(d):
    """Optional game.json. Bad values are ignored, not fatal."""
    try:
        with open(os.path.join(d, "game.json"), encoding="utf-8") as f: m = json.load(f)
    except (OSError, ValueError): return {}
    if not isinstance(m, dict): return {}
    out = {}
    for k in ("title", "description", "genre", "entry", "thumb"):
        if isinstance(m.get(k), str) and m[k].strip(): out[k] = m[k].strip()[:400]
    subs = m.get("subgenres")
    if isinstance(subs, list): out["subs"] = [s for s in subs if isinstance(s, str)]
    lo, hi = m.get("minP"), m.get("maxP")
    nums = re.findall(r"\d+", str(m.get("players", "")))
    if lo is None and nums: lo, hi = int(nums[0]), int(nums[-1])
    if isinstance(lo, int) and not isinstance(lo, bool) and lo >= 1:
        out["min_p"] = min(lo, 99); out["max_p"] = min(max(lo, hi if isinstance(hi, int) else lo), 99)
    if m.get("platform") in PLATFORMS: out["platform"] = m["platform"]
    elif isinstance(m.get("mobile"), bool): out["platform"] = "both" if m["mobile"] else "desktop-only"
    if m.get("metric_type") in METRICS: out["metric"] = m["metric_type"]
    if isinstance(m.get("cap"), (int, float)) and not isinstance(m["cap"], bool) and m["cap"] > 0: out["cap"] = m["cap"]
    if clean_embed(m.get("embed_path")): out["embed_path"] = clean_embed(m["embed_path"])
    # A game another container serves keeps its own files, so the folder can't be
    # searched for the hook. The manifest says whether that game sends scores.
    if isinstance(m.get("hook"), bool): out["hook"] = m["hook"]
    return out


def guess_title(d, entry, folder):
    if entry:
        try:
            with open(os.path.join(d, entry), encoding="utf-8", errors="ignore") as f:
                t = re.search(r"<title[^>]*>([^<]{1,80})</title>", f.read(20000), re.I)
            if t and t[1].strip(): return re.sub(r"\s+", " ", t[1]).strip()
        except OSError: pass
    return re.sub(r"[-_]+", " ", folder).strip().title()


def scan():
    if not os.path.isdir(LIB): return {"error": f"The games folder {LIB} isn't there. Check the volume in docker-compose.yml."}
    now, found = time.time(), {"new": [], "missing": [], "back": []}
    known = {g["folder"]: g for g in db.games()}
    names = [n for n in sorted(os.listdir(LIB)) if not n.startswith(".") and os.path.isdir(os.path.join(LIB, n)) and inside(LIB, os.path.join(LIB, n))]
    if not names and any(not g["missing"] for g in known.values()):
        # An empty folder with games on record is far more likely an unmounted share than a mass delete.
        return {"error": "The games folder is empty but the arcade knows some games, so nothing was changed. Is the share mounted?"}
    with db.tx():
        for n in names:
            d = os.path.join(LIB, n); m = read_manifest(d); g = known.get(n)
            entry = find_entry(d, m.get("entry", ""))
            thumb = m.get("thumb", "")
            if not (thumb and inside(d, os.path.join(d, thumb)) and os.path.isfile(os.path.join(d, thumb))):
                thumb = next((t for t in ("thumb.png", "thumb.jpg", "thumb.webp", "thumb.svg", "thumbnail.png") if os.path.isfile(os.path.join(d, t))), "")
            if g is None:
                slug = base = slugify(n); i = 2
                while db.row("SELECT 1 FROM game WHERE slug=?", slug): slug = f"{base}-{i}"; i += 1
                m.setdefault("title", guess_title(d, entry, n))
                db.run("INSERT INTO game(slug,folder,title,first_seen,last_seen) VALUES(?,?,?,?,?)", slug, n, m["title"], now, now)
                g = db.one(slug); found["new"].append(m["title"]); db.log("scan", f"Found {m['title']} in {n}")
            elif g["missing"]:
                found["back"].append(g["title"]); db.log("scan", f"{g['title']} is back")
            vals = {k: v for k, v in m.items() if k not in ("entry", "thumb", "embed_path", "hook") and k not in g["edited"]}
            if "subs" in vals: vals["subs"] = json.dumps(vals["subs"])
            embed = m.get("embed_path", "")
            # Set straight from the folder every scan, like entry and thumb: these
            # describe how the game is served, so removing one takes effect.
            vals.update(entry=entry, thumb=thumb, embed_path=embed, missing=0, last_seen=now,
                        hook=int(m.get("hook", False)) if embed else int(has_hook(d)))
            db.run(f"UPDATE game SET {','.join(k + '=?' for k in vals)} WHERE slug=?", *vals.values(), g["slug"])
        for n, g in known.items():
            if n not in names and not g["missing"]:
                db.run("UPDATE game SET missing=1 WHERE slug=?", g["slug"])
                found["missing"].append(g["title"]); db.log("scan", f"{g['title']} is missing. Its scores and settings are kept.")
        db.put("last_scan", now)
    return found


def problems(g):
    """(blocks showing it, worth fixing)"""
    stop, warn = [], []
    if g["missing"]: stop.append("folder missing")
    elif not g["entry"] and not g["embed_path"]: stop.append("no page to open")
    if not g["genre"]: stop.append("needs a genre")
    if not g["platform"]: stop.append("needs a device")
    if not g["subs"]: warn.append("no subgenre")
    if g["metric"] != "none" and not g["hook"]: warn.append("doesn't send scores yet")
    return stop, warn
