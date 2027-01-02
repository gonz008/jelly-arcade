import json, random, shutil, time
from datetime import date, timedelta
import db, rotation as R, scanner
D0 = date(2026, 10, 5)


def cfg(**k): db.put("settings", R.clean({**R.DEFAULTS, **k}))
def play(s, n, d=D0): [db.run("INSERT INTO play(slug,player,ts) VALUES(?,?,?)", s, f"p{i}", time.mktime(d.timetuple()) + i) for i in range(n)]
def stars(r): return [s["slug"] for s in r["slots"] if s["slug"]]


def test_months_and_floor():
    assert R.add(date(2026, 1, 31), "months", 1) == date(2026, 2, 28)
    assert R.add(date(2026, 11, 30), "months", 14) == date(2028, 1, 30)
    s = R.clean({"stars": 2, "slots": [{"players": "multi", "min": 1, "max": 1, "genres": ["a", "b"]}, {"players": "multi", "genres": ["b", "c"]}]})["slots"]
    assert (s[0]["min"], s[0]["max"]) == (2, 2) and s[1]["players"] == "any" and s[1]["genres"] == ["c"]
    for junk in ({}, {"stars": "x", "slots": [None, 3]}, {"len": -5, "intake_min": 9, "intake_max": 1}): R.clean(junk)


def test_nothing_shown_then_first(lib):
    lib("a", "hidden"); assert R.advance(D0) is None and R.live() is None
    lib("b"); R.advance(D0 + timedelta(days=2)); c = R.live()
    assert c["start"] == D0 and stars(c) == ["b"] and c["notes"]


def test_long_run_matches_projection(lib):
    rnd = random.Random(4)
    for trial in range(400):
        for t in ("game", "staple", "rotation", "pin", "play", "event", "kv"): db.run(f"DELETE FROM {t}")
        for x in list(lib.dir.iterdir()): shutil.rmtree(x)
        for i in range(rnd.randint(1, 22)):
            hi = rnd.choice([1, 1, 2, 4]); lib(f"g{i}", rnd.choice(["shown", "waiting", "hidden"]) if i else "shown", 1 if hi == 1 else 2, hi, rnd.choice(["puzzle-logic", "action-arcade"]), rnd.choice(scanner.PLATFORMS))
        c = R.clean({"unit": rnd.choice(["days", "weeks", "months"]), "len": rnd.randint(1, 3), "stars": rnd.randint(1, 6), "intake_max": rnd.randint(0, 3), "solo_every": rnd.randint(0, 4), "multi_every": rnd.randint(0, 4),
                     "staple_cap": rnd.randint(0, 5), "placement": rnd.choice(list(R.PLACEMENTS)), "slots": [{"players": rnd.choice(["any", "single", "multi"]), "genres": rnd.sample(["puzzle-logic", "action-arcade"], rnd.randint(0, 1))} for _ in range(6)]})
        db.put("settings", c); hidden = {g["slug"] for g in db.games() if g["state"] == "hidden"}
        R.advance(D0); plan = R.project(12); end = R.live()["end"]
        for p in plan:
            assert R.advance(end - timedelta(days=1)) is None
            R.advance(end); cur = R.live()
            assert cur["start"] == end == p["start"] and cur["end"] == p["end"] and cur["slots"] == p["slots"], (trial, cur, p)
            end = cur["end"]; st = {r["slug"] for r in db.rows("SELECT slug FROM staple")}; S = stars(cur)
            assert len(S) == len(set(S)) and not set(S) & st and not set(S) & hidden
            assert not c["staple_cap"] or len(st) <= c["staple_cap"]
            shown = {g["slug"] for g in db.games() if g["state"] == "shown"}
            assert len(S) == min(c["stars"], len(shown - st))


def test_no_repeat_before_everyone_had_a_turn(lib):
    for i in range(10): lib(f"g{i}")
    cfg(solo_every=0, multi_every=0); R.advance(D0); seen = stars(R.live()) + [s for p in R.project(4) for s in stars(p)]
    assert sorted(seen) == [f"g{i}" for i in range(10)]


def test_preferences_and_pins(lib):
    for i in range(4): lib(f"solo{i}")
    m = lib("team", "shown", 2, 4); w = lib("later", "waiting"); h = lib("secret", "hidden")
    cfg(intake_max=0, solo_every=0, multi_every=0, slots=[{}, {"players": "multi"}]); R.advance(D0)
    assert R.live()["slots"][1]["slug"] == m
    db.run("INSERT INTO pin VALUES(2,'A',?)", w); db.run("INSERT INTO pin VALUES(2,'B',?)", h)
    r = R.advance(R.live()["end"]); assert r["slots"][0]["slug"] == w and r["arrived"] == [w] and h not in stars(r) and r["notes"]
    assert db.one(h)["state"] == "hidden" and not db.rows("SELECT * FROM pin")


def test_promotion_uses_recent_plays(lib):
    for s in "abcdef": lib(s)
    cfg(solo_every=2, multi_every=0); R.advance(D0); first = stars(R.live()); play(first[0], 50, D0 - timedelta(days=30)); play(first[1], 3)
    R.advance(D0 + timedelta(days=14)); r = R.advance(D0 + timedelta(days=28))
    assert [p["slug"] for p in r["promoted"]] == [first[1]]


def test_outage_and_reroll(lib):
    for i in range(8): lib(f"g{i}")
    cfg(); R.advance(D0); R.advance(D0 + timedelta(days=100)); c = R.live()
    assert c["idx"] == 2 and (c["start"] - D0).days % 14 == 0 and c["start"] <= D0 + timedelta(days=100) < c["end"]
    t = c["start"] + timedelta(days=3); a = R.advance(t, True); b = R.advance(t, True)
    assert R.live()["idx"] == 3 and not set(stars(a)) & set(stars(b)) and not b["promoted"]


def test_scan_safety(lib):
    s = lib("Cool Game!", metric="score"); lib("two"); assert s == "cool-game" and db.one(s)["folder"] == "Cool Game!"
    assert "doesn't send scores yet" in scanner.problems(db.one(s))[1]
    db.run("UPDATE game SET title='Mine',edited='[\"title\"]' WHERE slug=?", s); scanner.scan(); assert db.one(s)["title"] == "Mine"
    shutil.move(lib.dir / "two", lib.dir.parent / "x"); assert scanner.scan()["missing"] == ["two"]
    shutil.move(lib.dir / "Cool Game!", lib.dir.parent / "y"); assert "error" in scanner.scan() and not db.one(s)["missing"]
    shutil.move(lib.dir.parent / "x", lib.dir / "two"); assert scanner.scan()["back"] == ["two"]
    (lib.dir / "evil").mkdir(); (lib.dir / "evil" / "game.json").write_text('{"entry":"../../etc/passwd","maxP":true,"cap":"x","subgenres":5}'); scanner.scan(); assert db.one("evil")["entry"] == ""


def names(n, lib, **k): return [lib(f"g{i:02}", **k) for i in range(n)]
def run(n): return [R.advance(R.live()["end"]) for _ in range(n)]


def test_random_advanced_rules_match_projection(lib):
    rnd = random.Random(11); seen = {}
    for trial in range(400):
        for t in ("game", "staple", "rotation", "pin", "play", "event", "kv"): db.run(f"DELETE FROM {t}")
        for x in list(lib.dir.iterdir()): shutil.rmtree(x)
        for i in range(rnd.randint(1, 16)): h = rnd.choice([1, 1, 4]); lib(f"g{i}", rnd.choice(["shown", "waiting", "waiting", "hidden"]) if i else "shown", 1 if h == 1 else 2, h)
        raw = {k: rnd.choice(list(c)) for k, c in R.CHOICES.items()}; raw["mode"] = rnd.choice(["advanced"] * 5 + ["simple"])
        raw |= {k: rnd.random() < .3 for k in ("debut", "only_new", "retire")} | {"stars": rnd.randint(1, 5), "intake_max": rnd.randint(0, 4), "solo_every": rnd.randint(0, 3), "multi_every": rnd.randint(0, 3), "staple_cap": rnd.randint(0, 4),
               "wait_n": rnd.randint(1, 4), "rest": rnd.randint(0, 4), "pct": rnd.randint(1, 100), "cycle": rnd.choice([0, 0, 2, 3]), "placement": rnd.choice(list(R.PLACEMENTS)), "slots": [{"players": rnd.choice(["any", "multi"]), "every": rnd.randint(0, 3)} for _ in range(5)]}
        c = R.clean(raw); db.put("settings", c); hidden = {g["slug"] for g in db.games() if g["state"] == "hidden"}
        for g in db.games(): play(g["slug"], rnd.randint(0, 4), D0 + timedelta(days=1))
        R.advance(D0)
        w = [g["slug"] for g in db.games() if g["state"] != "hidden"]
        if rnd.random() < .5: db.run("INSERT INTO pin VALUES(3,'A',?)", rnd.choice(w))
        for p in R.project(12):
            before = {r["slug"] for r in db.rows("SELECT slug FROM staple")}
            R.advance(p["start"]); cur = R.live(); S = stars(cur); st = {r["slug"] for r in db.rows("SELECT slug FROM staple")}
            for k in ("slots", "arrived", "promoted", "demoted", "notes", "start", "end"): assert cur[k] == p[k], (trial, k, c)
            assert len(S) == len(set(S)) and not set(S) & (st | hidden)
            if c["mode"] == "simple": assert st == before and not db.rows("SELECT 1 FROM game WHERE state='waiting'")
            for k in R.CHOICES: seen[(k, c[k])] = 1
    assert len(seen) == sum(len(c) for c in R.CHOICES.values())


def test_simple_ignores_but_keeps_advanced(lib):
    names(6, lib); lib("w1", "waiting"); lib("w2", "waiting")
    cfg(mode="simple", solo_every=1, spare="empty", only_new=True, staple_cap=2, slots=[{"players": "multi"}]); R.advance(D0); rs = [R.live()] + run(3)
    assert sorted(s for r in rs for s in stars(r)) == sorted([f"g{i:02}" for i in range(6)] + ["w1", "w2"]) and not db.rows("SELECT * FROM staple")
    assert R.settings()["only_new"] and R.settings()["slots"][0]["players"] == "multi"


def test_sitting_out(lib):
    names(5, lib); lib("team", "shown", 2, 4)
    cfg(promote="off", slots=[{"players": "multi"}]); R.advance(D0); assert all(r["slots"][0]["slug"] == "team" for r in run(3))
    db.run("DELETE FROM rotation"); db.run("UPDATE game SET last_star=NULL")
    cfg(promote="off", limbo="auto", slots=[{"players": "multi"}]); R.advance(D0); assert len({s for r in [R.live()] + run(2) for s in stars(r)}) == 6
    db.run("DELETE FROM rotation"); db.run("UPDATE game SET last_star=NULL")
    cfg(promote="off", limbo="manual", spare="empty"); R.advance(D0); rs = run(3); assert not stars(rs[2]) and rs[2]["notes"]
    cfg(promote="off", limbo="manual", spare="hold"); assert stars(R.live()) == []


def test_hold_debut_and_wait(lib):
    names(3, lib); cfg(promote="off", only_new=True, spare="hold", stars=1); R.advance(D0); rs = run(4); assert [r["slots"][0]["why"] for r in rs[2:]] == ["kept, nothing new to star"] * 2 and stars(rs[1]) == stars(rs[3])
    for i in range(4): lib(f"n{i}", "waiting")
    cfg(promote="off", debut=True, intake_min=3, intake_max=3, stars=2); rs = run(3); assert [len(r["arrived"]) for r in rs] == [2, 2, 0] and all(set(r["arrived"]) <= set(stars(r)) for r in rs)
    late = lib("late", "waiting"); cfg(promote="off", new_star="wait", wait_n=2, intake_min=1, stars=2); rs = run(3); assert rs[0]["arrived"] == [late] and [late in stars(r) for r in rs] == [False, False, True]


def test_staple_choices(lib):
    names(8, lib); cfg(promote="percent", pct=50, staple_cap=0, picker="unique"); R.advance(D0); a, b = stars(R.live())
    for i in range(9): db.run("INSERT INTO play(slug,player,ts) VALUES(?,?,?)", a, "sam" if i % 2 else "Sam", time.mktime(D0.timetuple()) + i)
    play(b, 2); r = run(1)[0]; assert [p["slug"] for p in r["promoted"]] == [b]
    cfg(promote="slots", stars=2, staple_cap=1, cap_pick="oldest", rest=2, retire=True, slots=[{"every": 1}, {}]); rs = run(3)     # by the fourth the retired game may be back in slot A
    assert all(len(r["promoted"]) == 1 for r in rs) and rs[0]["demoted"][0]["slug"] == b and b not in [s for r in rs[:2] for s in stars(r)]
    assert len({p["slug"] for r in rs for p in r["promoted"]}) == 3


def test_repeating_picks_and_reroll_history(lib):
    names(9, lib); cfg(cycle=2, promote="off"); R.advance(D0); db.run("INSERT INTO pin VALUES(2,'A','g05')"); rs = run(5); assert [r["slots"][0]["slug"] == "g05" for r in rs] == [True, False, True, False, True]
    cfg(promote="percent"); r = run(1)[0]; assert r["promoted"]; R.advance(R.live()["start"], True); assert R.live()["promoted"] == r["promoted"]


def test_embed_path_must_stay_on_this_machine():
    # Anything that could name another host is dropped rather than trusted.
    for bad in ("https://evil.test/x", "//evil.test/x", "/ext/../../etc", "/ext/a/../../b",
                "/games/x", "ext/x", "/ext/", "", "  ", None, 5, True, "/ext/a\\b",
                "http://127.0.0.1:8454/ext/a", "/ext/a?x=1", "/ext/a#f", "/ext/a b"):
        assert scanner.clean_embed(bad) == "", bad
    # A plain path is kept, and always ends in a slash so it joins cleanly.
    assert scanner.clean_embed("/ext/tanks") == "/ext/tanks/"
    assert scanner.clean_embed("/ext/tanks/") == "/ext/tanks/"
    assert scanner.clean_embed("  /ext/sub/game-2.0_x~y  ") == "/ext/sub/game-2.0_x~y/"


def test_embedded_game_needs_no_files(lib):
    # The folder holds only a manifest: the game itself lives in another container.
    s = lib("tanks", page=False, embed_path="/ext/tanks", metric="wins", hook=True)
    g = db.one(s)
    assert g["embed_path"] == "/ext/tanks/" and g["entry"] == ""
    # No page on disk is no longer a reason it can't be shown, and the manifest is
    # what says it sends scores, since its files can't be searched for the hook.
    assert scanner.problems(g)[0] == [] and g["hook"] == 1
    assert "doesn't send scores yet" not in scanner.problems(g)[1]

    # A bad path is dropped, and then it is a game with no page again.
    (lib.dir / "tanks" / "game.json").write_text(json.dumps(
        {"title": "tanks", "genre": "puzzle-logic", "platform": "both", "embed_path": "https://evil.test/x"}))
    scanner.scan(); g = db.one(s)
    assert g["embed_path"] == "" and "no page to open" in scanner.problems(g)[0]


def test_embed_path_column_is_added_to_an_existing_database(tmp_path, monkeypatch):
    # A database made before this column existed must gain it, not crash.
    monkeypatch.setattr(db, "DATA", str(tmp_path / "old"))
    c = db.conn()
    c.execute("ALTER TABLE game DROP COLUMN embed_path")
    assert "embed_path" not in {r["name"] for r in c.execute("PRAGMA table_info(game)")}
    db.migrate(c)
    assert "embed_path" in {r["name"] for r in c.execute("PRAGMA table_info(game)")}
    db.migrate(c)  # running it again changes nothing
