import os, sys, json, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import db, scanner


@pytest.fixture
def lib(tmp_path, monkeypatch):
    L = tmp_path / "lib"; L.mkdir()
    monkeypatch.setattr(db, "DATA", str(tmp_path / "data")); monkeypatch.setattr(scanner, "LIB", str(L))
    monkeypatch.setenv("ADMIN_PASSWORD", "pw")
    def add(name, state="shown", lo=1, hi=1, genre="puzzle-logic", platform="both", metric="none", hook=False, page=True, **m):
        d = L / name; d.mkdir()
        if page: (d / "index.html").write_text(f"<title>{name}</title>" + ("<script src=/arcade.js></script>" if hook else ""))
        (d / "game.json").write_text(json.dumps({"title": name, "genre": genre, "subgenres": ["word"], "minP": lo, "maxP": hi, "platform": platform, "metric_type": metric, "hook": hook, **m}))
        scanner.scan(); s = scanner.slugify(name); db.run("UPDATE game SET state=? WHERE slug=?", state, s); return s
    add.dir = L; return add
