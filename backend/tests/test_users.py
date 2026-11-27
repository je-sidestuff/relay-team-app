import io
import os
import sys

os.environ["DB_ADAPTER"] = "sqlite"
os.environ["DB_PATH"] = ":memory:"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app import app  # noqa: E402


def login(username, password):
    c = app.test_client()
    r = c.post("/api/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.get_json()
    return c


def test_dev_mode_and_login_logout():
    c = app.test_client()
    assert c.get("/api/config").get_json() == {"dev_mode": True}
    me = c.get("/api/me").get_json()
    assert me["user"] is None
    assert me["permissions"] == ["view_gallery"]  # visitors get the default role
    bad = c.post("/api/login", json={"username": "testuser", "password": "x"})
    assert bad.status_code == 401
    r = c.post("/api/login", json={"username": "testuser", "password": "bigsecret"})
    assert r.get_json()["user"]["username"] == "testuser"
    assert c.get("/api/me").get_json()["user"]["username"] == "testuser"
    c.post("/api/logout")
    assert c.get("/api/me").get_json()["user"] is None


def test_all_seeded_users_log_in():
    for u, p in [
        ("devuser1", "bigsecret1"),
        ("devuser2", "bigsecret2"),
        ("devadmin", "adminsecret"),
        ("testmanager", "managersecret"),
    ]:
        login(u, p)


def test_seeded_roles():
    perms = lambda c: set(c.get("/api/me").get_json()["permissions"])  # noqa: E731
    assert perms(login("testuser", "bigsecret")) == {"view_gallery"}
    mgr = perms(login("testmanager", "managersecret"))
    assert "manage_users" in mgr and "manage_privileges" not in mgr
    assert "manage_privileges" in perms(login("devadmin", "adminsecret"))


def test_panes_are_permission_gated():
    anon = app.test_client()
    assert anon.get("/api/cats").status_code == 200
    assert anon.get("/api/litter-box").status_code == 403
    assert anon.get("/api/users").status_code == 403
    assert login("testuser", "bigsecret").get("/api/users").status_code == 403
    assert login("testmanager", "managersecret").get("/api/users").status_code == 200


def test_admin_creates_assigns_and_deletes():
    admin = login("devadmin", "adminsecret")
    r = admin.post("/api/users", json={"username": "kit", "password": "kitsecret"})
    assert r.status_code == 201 and r.get_json()["role"] == "user"
    uid = r.get_json()["id"]
    assert admin.post("/api/users", json={"username": "kit", "password": "x"}).status_code == 409

    kit = login("kit", "kitsecret")
    assert kit.get("/api/litter-box").status_code == 403

    r = admin.put(f"/api/users/{uid}/role", json={"role": "caretaker"})
    assert r.status_code == 200 and r.get_json()["role"] == "caretaker"
    assert kit.get("/api/litter-box").status_code == 200  # role is read each request
    assert admin.put(f"/api/users/{uid}/role", json={"role": "wizard"}).status_code == 400

    assert admin.delete(f"/api/users/{uid}").status_code == 204
    assert app.test_client().post(
        "/api/login", json={"username": "kit", "password": "kitsecret"}
    ).status_code == 401


def test_manager_cannot_manage_privileges():
    mgr = login("testmanager", "managersecret")
    r = mgr.post("/api/users", json={"username": "mkit", "password": "s"})
    assert r.status_code == 201
    uid = r.get_json()["id"]
    assert mgr.put(f"/api/users/{uid}/role", json={"role": "admin"}).status_code == 403
    assert (
        mgr.post(
            "/api/users", json={"username": "mkit2", "password": "s", "role": "admin"}
        ).status_code
        == 403
    )
    admin_id = next(
        u["id"] for u in mgr.get("/api/users").get_json()["users"] if u["username"] == "devadmin"
    )
    assert mgr.delete(f"/api/users/{admin_id}").status_code == 403
    assert mgr.delete(f"/api/users/{uid}").status_code == 204


# ---- profiles and persistent cats ------------------------------------------

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
SVG = b'<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8"></svg>'


def make_cat(client, **body):
    body.setdefault("image_url", "http://example.test/cat.jpg")
    return client.post("/api/cats", json=body)


def upload(client, data, name="a.png"):
    return client.post(
        "/api/profile/picture",
        data={"picture": (io.BytesIO(data), name)},
        content_type="multipart/form-data",
    )


def test_cats_are_persisted_in_the_database_and_show_their_creator():
    from app import user_store

    c = login("testuser", "bigsecret")
    cat = make_cat(c, name="Tom").get_json()
    assert cat["created_by"]["username"] == "testuser"
    assert user_store.cat_get(cat["id"])["name"] == "Tom"  # a row, not a dict
    assert any(x["id"] == cat["id"] for x in app.test_client().get("/api/cats").get_json())
    stray = make_cat(app.test_client(), name="Stray").get_json()
    assert stray["created_by"]["username"] == "a visitor"
    assert c.delete(f"/api/cats/{cat['id']}").status_code == 204
    assert c.get(f"/api/cats/{cat['id']}").status_code == 404
    c.delete(f"/api/cats/{stray['id']}")


def test_profile_description_and_picture():
    c = login("devuser1", "bigsecret1")
    assert app.test_client().get("/api/profile").status_code == 401
    r = c.put("/api/profile", json={"description": "I like naps"})
    assert r.status_code == 200 and r.get_json()["description"] == "I like naps"
    assert r.get_json()["avatar_url"] is None

    assert upload(c, b"<html>nope</html>").status_code == 400
    for data, name, ctype in [(PNG, "a.png", "image/png"), (SVG, "a.svg", "image/svg+xml")]:
        ok = upload(c, data, name)
        assert ok.status_code == 200
        img = c.get(ok.get_json()["avatar_url"])
        assert img.status_code == 200 and img.mimetype == ctype and img.data == data
        assert "sandbox" in img.headers["Content-Security-Policy"]

    cat = make_cat(c, name="Pic").get_json()
    assert cat["created_by"]["description"] == "I like naps"
    assert cat["created_by"]["avatar_url"]
    c.delete(f"/api/cats/{cat['id']}")


def test_only_cat_colourers_pick_a_colour_and_it_borders_their_cats():
    from users import COLOURS

    plain = login("devuser2", "bigsecret2")
    assert plain.put("/api/profile", json={"colour": COLOURS["red"]}).status_code == 403
    assert plain.get("/api/profile").get_json()["can_colour"] is False

    col = login("testcolourist", "colourersecret")
    assert col.put("/api/profile", json={"colour": "#123456"}).status_code == 400
    assert col.put("/api/profile", json={"colour": COLOURS["purple"]}).status_code == 200
    mine = make_cat(col, name="Violet").get_json()
    assert mine["border_colour"] == COLOURS["purple"]
    assert make_cat(plain, name="Plain").get_json()["border_colour"] == ""
    # the border is fixed when the cat is made: changing colour later keeps it
    col.put("/api/profile", json={"colour": COLOURS["gold"]})
    assert col.get(f"/api/cats/{mine['id']}").get_json()["border_colour"] == COLOURS["purple"]
    col.delete(f"/api/cats/{mine['id']}")


def test_cat_shower_limits_who_sees_a_cat_to_cat_seers():
    shower = login("testshower", "showersecret")
    seer = login("testseer", "seersecret")
    plain = login("testuser", "bigsecret")

    assert make_cat(plain, name="x", visibility="seers").status_code == 403
    assert make_cat(shower, name="x", visibility="nobody").status_code == 400

    secret = make_cat(shower, name="Secret", visibility="seers").get_json()
    public = make_cat(shower, name="Public").get_json()
    names = lambda c: {x["name"] for x in c.get("/api/cats").get_json()}  # noqa: E731
    assert {"Secret", "Public"} <= names(shower)  # the creator always sees their own
    assert {"Secret", "Public"} <= names(seer)
    assert "Public" in names(plain) and "Secret" not in names(plain)
    assert "Secret" not in names(app.test_client())
    assert plain.get(f"/api/cats/{secret['id']}").status_code == 404
    assert seer.get(f"/api/cats/{secret['id']}").status_code == 200
    assert plain.delete(f"/api/cats/{secret['id']}").status_code == 404
    shower.delete(f"/api/cats/{secret['id']}")
    shower.delete(f"/api/cats/{public['id']}")


def test_a_cat_outlives_its_creator():
    admin = login("devadmin", "adminsecret")
    uid = admin.post("/api/users", json={"username": "gone", "password": "s"}).get_json()["id"]
    cat = make_cat(login("gone", "s"), name="Orphan").get_json()
    admin.delete(f"/api/users/{uid}")
    again = admin.get(f"/api/cats/{cat['id']}").get_json()
    assert again["created_by"]["username"] == "gone"
    admin.delete(f"/api/cats/{cat['id']}")
