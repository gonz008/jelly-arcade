import re, io, db, app as A, rotation as R



def client(): A.app.secret_key = "t"; A.recent.clear(); return A.app.test_client()
def tok(h): return re.search(r'name="csrf" value="([^"]+)"', h)[1]
def signin(c): assert c.post("/admin/login", data={"password": "pw"}).status_code == 302; return tok(c.get("/admin").text)
def score(c, v, who="Sam", slug="snake", **k): return c.post("/api/scores", json={"slug": slug, "player": who, "value": v}, **k)


def test_every_page(lib):
    lib("snake", metric="score", hook=True); lib("team", hi=4, lo=2, genre=""); lib("wait", "waiting", description='<b>"hi"</b>'); lib("hid", "hidden")
    c = client(); assert c.get("/").status_code == 200; assert c.get("/admin").status_code == 302
    t = signin(c); R.advance()
    for u in ("/", "/widget", "/api/arcade", "/healthz", "/game/snake", "/admin", "/admin/game/snake", "/admin/schedule", "/admin/schedule?n=12", "/admin/rules", "/admin/tags", "/admin/log"):
        r = c.get(u); assert r.status_code == 200, u
    assert c.get("/game/nope").status_code == 404 and client().get("/game/hid").status_code == 404 and c.get("/game/hid").status_code == 200
    r = c.post("/admin/rules", data={"csrf": t, "do": "preview", "stars": 3, "unit": "days", "len": 5}); assert "Preview only" in r.text and R.settings()["stars"] == 2
    c.post("/admin/rules", data={"csrf": t, "do": "save", "stars": 3, "unit": "days", "len": 5, "s1_players": "multi", "s1_min": "1"}); assert R.settings()["stars"] == 3 and R.settings()["slots"][1]["min"] == 2


def test_admin_guard(lib, monkeypatch):
    lib("snake"); c = client()
    assert c.post("/admin/login", data={"password": "no"}).status_code == 200 and c.get("/admin").status_code == 302
    assert c.post("/admin/login", data={"password": "pw"}, headers={"Origin": "http://evil"}).status_code == 400
    t = signin(c); go = lambda **k: c.post("/admin/state", data={"slug": "snake", "to": "hidden", **k.pop("d", {})}, **k)
    assert go().status_code == 400 and go(d={"csrf": "-"}).status_code == 400 and go(d={"csrf": t}, headers={"Origin": "http://localhost:8586"}).status_code == 400
    assert db.one("snake")["state"] == "shown"; go(d={"csrf": t}); assert db.one("snake")["state"] == "hidden"
    # a Remote-User header counts only from a trusted proxy
    import ipaddress; h = {"Remote-User": "gon"}; monkeypatch.setattr(A, "ADMIN_USERS", {"gon"}); d = client()
    assert d.get("/admin", headers=h).status_code == 302; monkeypatch.setattr(A, "PROXIES", [ipaddress.ip_network("127.0.0.1/32")])
    assert d.get("/admin", headers=h).status_code == 200 and d.get("/admin", headers={"Remote-User": "kid"}).status_code == 302
    assert client().post("/admin/state", data={"slug": "snake", "to": "shown", "csrf": "-"}, headers=h).status_code == 400
    assert c.post("/admin/login?next=//evil.com", data={"password": "pw"}).location == "/admin"


def test_scores(lib):
    lib("snake", metric="score", hook=True, cap=100); lib("maze", metric="time", hook=True); lib("plain"); c = client()
    assert score(c, 10).json["rank"] == 1 and score(c, 30, "Ana").json["rank"] == 1 and score(c, 20, "sam").json == {"rank": 2, "best": True, "board": [{"player": "Ana", "value": "30"}, {"player": "Sam", "value": "20"}]}
    assert score(c, 5).json["best"] is False
    for v in (101, -1, True, "9", None, float("nan"), float("inf")): assert score(c, v).status_code == 400, v
    assert score(c, 5, "  ").status_code == 400 and score(c, 5, slug="plain").status_code == 400 and score(c, 5, slug="x").status_code == 404
    assert score(c, 5, headers={"Origin": "http://localhost:8586"}).status_code == 400
    assert score(c, 90, "A", "maze").json["board"][0]["value"] == "1:30" and score(c, 60, "B", "maze").json["rank"] == 1
    assert score(c, 1, "<script>alert(1)</script>").status_code == 200 and "<script>alert" not in c.get("/game/snake").text
    assert [score(c, 5).status_code for _ in range(40)][-1] == 400
    c.post("/api/plays", json={"slug": "snake", "player": "Sam"}); c.post("/api/plays", json={"slug": "snake", "player": "sam"}); assert db.row("SELECT COUNT(*) n FROM play")["n"] == 1


def test_editing(lib):
    lib("snake"); lib("bare", "hidden", genre="", platform=""); c = client(); t = signin(c)
    c.post("/admin/state", data={"csrf": t, "slug": "bare", "to": "shown"}); assert db.one("bare")["state"] == "hidden"
    c.post("/admin/game/bare", data={"csrf": t, "title": "Bare", "genre": "party-social", "platform": "both", "min_p": 3, "max_p": 1, "metric": "nope", "subs": ["word", "zzz"], "to": "shown", "picture": (io.BytesIO(b"\x89PNG123"), "a.png")})
    g = db.one("bare"); assert (g["state"], g["min_p"], g["max_p"], g["metric"], g["subs"]) == ("shown", 3, 3, "none", ["word"]) and c.get("/thumb/bare").status_code == 200
    c.post("/admin/game/bare", data={"csrf": t, "title": "Bare", "genre": "party-social", "platform": "both", "picture": (io.BytesIO(b"<svg onload=1>"), "a.svg")}); assert c.get("/thumb/bare").data.startswith(b"\x89PNG")
    c.post("/admin/tags", data={"csrf": t, "kind": "genres", "do": "remove", "slug": "party-social"}); assert db.one("bare")["genre"] == ""
    assert "bare" not in c.get("/").text.lower()
    R.advance(); on = R.live()["slots"][0]["slug"]; c.post("/admin/state", data={"csrf": t, "slug": on, "to": "hidden"}); assert R.live()["slots"][0]["slug"] is None
    assert c.post("/admin/schedule", data={"csrf": t, "do": "end", "end": "2099-01-01"}).status_code == 302 and R.live()["end"].year == 2099


def test_game_files(lib):
    lib("snake"); (lib.dir / "snake" / ".git").mkdir(); (lib.dir / "snake" / ".git" / "config").write_text("x"); (lib.dir / "secret.txt").write_text("s"); f = A.files.test_client()
    assert f.get("/snake/index.html").status_code == 200 and f.get("/snake/").location.endswith("/snake/index.html") and f.get("/arcade.js").status_code == 200
    for u in ("/snake/.git/config", "/snake/../secret.txt", "/snake/%2e%2e/secret.txt", "/snake/..%2fsecret.txt", "/none/index.html"): assert f.get(u).status_code == 404, u


def test_embedded_game_page(lib, monkeypatch):
    lib("tanks", page=False, embed_path="/ext/tanks", metric="wins", hook=True)
    monkeypatch.setattr(A, "GAMES_URL", "https://morgul.example:8454")
    c = client(); r = c.get("/game/tanks")
    assert r.status_code == 200 and 'src="https://morgul.example:8454/ext/tanks/"' in r.text
    # Scores still have to come from the arcade page, exactly as for a local game.
    assert score(c, 3, "Sam", "tanks").json["rank"] == 1
    assert score(c, 3, "Sam", "tanks", headers={"Origin": "http://localhost:8586"}).status_code == 400
