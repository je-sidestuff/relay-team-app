"""Internal user model, and the persistent cat store that shares its database.

A deliberately small custom implementation instead of a library such as
Flask-Login + SQLAlchemy: all we need for now is a users table (with a profile
and a picture), salted password hashes, a role per user, a cats table and a
session cookie. Password hashing comes from werkzeug (already installed with
Flask) and sqlite from the standard library, so this adds no dependencies.
Postgres is a second adapter behind the same interface (psycopg is imported
only if you select it).

Select the adapter with DB_ADAPTER=sqlite|postgres.
  sqlite:   DB_PATH (default backend/data/app.db, or ":memory:")
  postgres: DATABASE_URL
"""
import os
import sqlite3
import threading

from werkzeug.security import check_password_hash, generate_password_hash

# Roles are pre-cooked (no custom roles yet): a role is a set of permissions.
# The view_* permissions decide which panes a user can even see exist; the cat_*
# ones decide what they can do with cats.
PERMISSIONS = (
    "view_relays",        # the Relays page
    "view_runners",       # the Runners page
    "view_team_events",   # the Team Events page
    "contact_team",       # send a message on the Contact page
    "manage_roster",      # add and delete relays, runners and team events
    "view_messages",      # read the messages sent through Contact
    "view_gallery",       # the cat gallery
    "view_litter_box",    # the litter box room pane
    "view_users",         # the manage users pane (the list of users)
    "manage_users",       # create and delete users
    "manage_privileges",  # assign roles to users
    "cat_colourer",       # pick a colour in your profile: a border on the cats you create
    "cat_shower",         # choose, when creating a cat, who may see it
    "cat_seer",           # see the cats that were limited to cat seers
)
_PUBLIC = ["view_relays", "view_runners", "view_team_events", "contact_team", "view_gallery"]
ROLES = {
    "user": list(_PUBLIC),
    # runs the roster, reads messages
    "coach": _PUBLIC + ["manage_roster", "view_messages"],
    "caretaker": _PUBLIC + ["view_litter_box"],
    "colourist": _PUBLIC + ["cat_colourer"],
    "shower": _PUBLIC + ["cat_shower"],
    "seer": _PUBLIC + ["cat_seer"],
    # everything except managing user privileges
    "manager": [p for p in PERMISSIONS if p != "manage_privileges"],
    "admin": list(PERMISSIONS),
}
DEFAULT_ROLE = "user"  # new users, and visitors who aren't logged in


def permissions_for(role):
    return list(ROLES.get(role, ROLES[DEFAULT_ROLE]))


# The colours a cat colourer may pick (name -> border colour). A fixed list
# keeps the profile form a plain dropdown.
COLOURS = {
    "red": "#d64545",
    "orange": "#e8892b",
    "gold": "#d4a514",
    "green": "#3a9d5d",
    "teal": "#2a9d9d",
    "blue": "#3b7dd8",
    "purple": "#8e5bd0",
    "pink": "#e06aa8",
}

# Who may see a cat.
VISIBILITIES = ("everyone", "seers")

# Seeded in dev mode only. Plain-text secrets live here on purpose: dev only.
DEV_USERS = [
    ("devuser1", "bigsecret1", "user"),
    ("devuser2", "bigsecret2", "user"),
    ("testuser", "bigsecret", "user"),
    ("devadmin", "adminsecret", "admin"),
    ("testmanager", "managersecret", "manager"),
    ("testcoach", "coachsecret", "coach"),
    ("testcolourist", "colourersecret", "colourist"),
    ("testshower", "showersecret", "shower"),
    ("testseer", "seersecret", "seer"),
]

_COLUMNS = ("id", "username", "password_hash", "role", "description", "colour", "avatar_rev")
_SELECT = "SELECT id, username, password_hash, role, description, colour, avatar_rev FROM users"
_CAT_COLUMNS = (
    "id", "name", "description", "image_url", "owner_id", "owner_name",
    "border_colour", "visibility", "created_at",
)
_CAT_SELECT = (
    "SELECT id, name, description, image_url, owner_id, owner_name,"
    " border_colour, visibility, created_at FROM cats"
)

# The roster: relays, runners and team events share one table, told apart by
# kind. `detail` is free text (a relay's legs, a runner's pace, an event's note).
KINDS = ("relay", "runner", "event")
_ENTRY_COLUMNS = ("id", "kind", "name", "detail", "when_text", "created_by", "created_at")
_ENTRY_SELECT = "SELECT id, kind, name, detail, when_text, created_by, created_at FROM entries"
_MESSAGE_COLUMNS = ("id", "name", "email", "body", "user_id", "created_at")
_MESSAGE_SELECT = "SELECT id, name, email, body, user_id, created_at FROM messages"

# Columns added after the first release; an older database gets the ones it lacks.
_ADDED_USER_COLUMNS = [
    ("role", "TEXT NOT NULL DEFAULT 'user'"),
    ("description", "TEXT NOT NULL DEFAULT ''"),
    ("colour", "TEXT NOT NULL DEFAULT ''"),
    ("avatar_rev", "INTEGER NOT NULL DEFAULT 0"),
    ("avatar_type", "TEXT NOT NULL DEFAULT ''"),
]


class _SqlStore:
    """Users and cats over a DB-API connection. An adapter supplies the
    connection (_run) and the few dialect differences."""

    _ph = "?"
    _pk = "INTEGER PRIMARY KEY AUTOINCREMENT"
    _blob = "BLOB"
    _real = "REAL"

    def _run(self, sql, args=(), fetch=False):
        raise NotImplementedError

    def _add_column(self, table, column, definition):
        raise NotImplementedError

    def _migrate(self):
        self._run(
            "CREATE TABLE IF NOT EXISTS users ("
            f" id {self._pk},"
            " username TEXT NOT NULL UNIQUE,"
            " password_hash TEXT NOT NULL,"
            " role TEXT NOT NULL DEFAULT 'user')"
        )
        for column, definition in _ADDED_USER_COLUMNS:
            self._add_column("users", column, definition)
        self._add_column("users", "avatar", self._blob)
        # The owner is kept by name as well, so a cat outlives the user who made
        # it and still says who created it. The border colour is the one in
        # force when the cat was created.
        self._run(
            "CREATE TABLE IF NOT EXISTS cats ("
            " id TEXT PRIMARY KEY,"
            " name TEXT NOT NULL,"
            " description TEXT NOT NULL DEFAULT '',"
            " image_url TEXT NOT NULL,"
            " owner_id INTEGER,"
            " owner_name TEXT NOT NULL DEFAULT '',"
            " border_colour TEXT NOT NULL DEFAULT '',"
            " visibility TEXT NOT NULL DEFAULT 'everyone',"
            f" created_at {self._real} NOT NULL DEFAULT 0)"
        )

        self._run(
            "CREATE TABLE IF NOT EXISTS entries ("
            f" id {self._pk},"
            " kind TEXT NOT NULL,"
            " name TEXT NOT NULL,"
            " detail TEXT NOT NULL DEFAULT '',"
            " when_text TEXT NOT NULL DEFAULT '',"
            " created_by TEXT NOT NULL DEFAULT '',"
            f" created_at {self._real} NOT NULL DEFAULT 0)"
        )
        self._run(
            "CREATE TABLE IF NOT EXISTS messages ("
            f" id {self._pk},"
            " name TEXT NOT NULL DEFAULT '',"
            " email TEXT NOT NULL DEFAULT '',"
            " body TEXT NOT NULL,"
            " user_id INTEGER,"
            f" created_at {self._real} NOT NULL DEFAULT 0)"
        )

    def _q(self, sql):
        return sql.replace("?", self._ph)

    def _rows(self, sql, args=(), cols=_COLUMNS):
        return [dict(zip(cols, r)) for r in self._run(self._q(sql), args, True)]

    def _row(self, sql, args=(), cols=_COLUMNS):
        rows = self._rows(sql, args, cols)
        return rows[0] if rows else None

    # ---- users ----
    def get_by_username(self, username):
        return self._row(f"{_SELECT} WHERE username = ?", (username,))

    def get_by_id(self, user_id):
        return self._row(f"{_SELECT} WHERE id = ?", (user_id,))

    def list(self):
        return self._rows(f"{_SELECT} ORDER BY id")

    def create(self, username, password_hash, role=DEFAULT_ROLE):
        self._run(
            self._q("INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)"),
            (username, password_hash, role),
        )

    def set_role(self, user_id, role):
        self._run(self._q("UPDATE users SET role = ? WHERE id = ?"), (role, user_id))

    def delete(self, user_id):
        self._run(self._q("DELETE FROM users WHERE id = ?"), (user_id,))

    def set_profile(self, user_id, description, colour):
        self._run(
            self._q("UPDATE users SET description = ?, colour = ? WHERE id = ?"),
            (description, colour, user_id),
        )

    def set_avatar(self, user_id, data, content_type):
        self._run(
            self._q(
                "UPDATE users SET avatar = ?, avatar_type = ?, avatar_rev = avatar_rev + 1"
                " WHERE id = ?"
            ),
            (self._blob_arg(data), content_type, user_id),
        )

    def get_avatar(self, user_id):
        """(bytes, content_type), or None if the user has no picture."""
        rows = self._run(
            self._q("SELECT avatar, avatar_type FROM users WHERE id = ?"), (user_id,), True
        )
        if not rows or rows[0][0] is None or not rows[0][1]:
            return None
        return bytes(rows[0][0]), rows[0][1]

    def _blob_arg(self, data):
        return data

    # ---- cats ----
    def cat_list(self):
        return self._rows(f"{_CAT_SELECT} ORDER BY created_at DESC, id", cols=_CAT_COLUMNS)

    def cat_get(self, cat_id):
        return self._row(f"{_CAT_SELECT} WHERE id = ?", (cat_id,), cols=_CAT_COLUMNS)

    def cat_create(self, cat):
        self._run(
            self._q(
                "INSERT INTO cats (id, name, description, image_url, owner_id, owner_name,"
                " border_colour, visibility, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
            ),
            tuple(cat[c] for c in _CAT_COLUMNS),
        )

    def cat_update(self, cat_id, name, description):
        self._run(
            self._q("UPDATE cats SET name = ?, description = ? WHERE id = ?"),
            (name, description, cat_id),
        )

    def cat_delete(self, cat_id):
        self._run(self._q("DELETE FROM cats WHERE id = ?"), (cat_id,))

    # ---- roster entries ----
    def entry_list(self, kind):
        return self._rows(
            f"{_ENTRY_SELECT} WHERE kind = ? ORDER BY id", (kind,), cols=_ENTRY_COLUMNS
        )

    def entry_get(self, entry_id):
        return self._row(f"{_ENTRY_SELECT} WHERE id = ?", (entry_id,), cols=_ENTRY_COLUMNS)

    def entry_create(self, kind, name, detail, when_text, created_by, created_at):
        self._run(
            self._q(
                "INSERT INTO entries (kind, name, detail, when_text, created_by, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?)"
            ),
            (kind, name, detail, when_text, created_by, created_at),
        )
        return self._row(
            f"{_ENTRY_SELECT} WHERE kind = ? ORDER BY id DESC", (kind,), cols=_ENTRY_COLUMNS
        )

    def entry_delete(self, entry_id):
        self._run(self._q("DELETE FROM entries WHERE id = ?"), (entry_id,))

    # ---- contact messages ----
    def message_list(self):
        return self._rows(
            f"{_MESSAGE_SELECT} ORDER BY created_at DESC, id DESC", cols=_MESSAGE_COLUMNS
        )

    def message_create(self, name, email, body, user_id, created_at):
        self._run(
            self._q(
                "INSERT INTO messages (name, email, body, user_id, created_at)"
                " VALUES (?, ?, ?, ?, ?)"
            ),
            (name, email, body, user_id, created_at),
        )


class SqliteUserStore(_SqlStore):
    def __init__(self, path):
        if path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._migrate()

    def _run(self, sql, args=(), fetch=False):
        with self._lock, self._db:
            cur = self._db.execute(sql, args)
            return cur.fetchall() if fetch else None

    def _add_column(self, table, column, definition):
        cols = [r[1] for r in self._run(f"PRAGMA table_info({table})", (), True)]
        if column not in cols:
            self._run(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


class PostgresUserStore(_SqlStore):
    _ph = "%s"
    _pk = "SERIAL PRIMARY KEY"
    _blob = "BYTEA"
    _real = "DOUBLE PRECISION"

    def __init__(self, url):
        import psycopg  # optional dependency: pip install "psycopg[binary]"

        self._db = psycopg.connect(url, autocommit=True)
        self._migrate()

    def _run(self, sql, args=(), fetch=False):
        cur = self._db.execute(sql, args)
        return cur.fetchall() if fetch else None

    def _add_column(self, table, column, definition):
        self._run(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} {definition}")

    def _blob_arg(self, data):
        return bytes(data)


def make_store(adapter=None):
    adapter = (adapter or os.environ.get("DB_ADAPTER", "sqlite")).lower()
    if adapter == "sqlite":
        default = os.path.join(os.path.dirname(__file__), "data", "app.db")
        return SqliteUserStore(os.environ.get("DB_PATH", default))
    if adapter == "postgres":
        return PostgresUserStore(os.environ["DATABASE_URL"])
    raise ValueError(f"unknown DB_ADAPTER {adapter!r} (sqlite or postgres)")


def seed_dev_users(store):
    """Create the dev users that don't exist yet; existing ones are left alone."""
    for username, password, role in DEV_USERS:
        if not store.get_by_username(username):
            store.create(username, generate_password_hash(password), role)


def create_user(store, username, password, role=DEFAULT_ROLE):
    store.create(username, generate_password_hash(password), role)


def authenticate(store, username, password):
    user = store.get_by_username(username or "")
    if user and check_password_hash(user["password_hash"], password or ""):
        return user
    return None


def sniff_image(data):
    """The content type of a picture we accept, from its bytes, or None."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    head = data[:512].lstrip().lower()
    if head.startswith((b"<svg", b"<?xml")) and b"<svg" in data[:2048].lower():
        return "image/svg+xml"
    return None
