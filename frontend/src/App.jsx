import { useState, useEffect, useCallback } from "react";

const API = "/api/cats";

// Panes a user can see, and the permission that makes each one exist for them.
const VIEWS = [
  { id: "relays", label: "Relays", permission: "view_relays" },
  { id: "runners", label: "Runners", permission: "view_runners" },
  { id: "events", label: "Team Events", permission: "view_team_events" },
  // Profile needs a login rather than a permission; see App.
  { id: "profile", label: "Profile", login: true },
  { id: "contact", label: "Contact", permission: "contact_team" },
  { id: "gallery", label: "Gallery", permission: "view_gallery" },
  { id: "litter", label: "Litter Box Room", permission: "view_litter_box" },
  { id: "users", label: "Manage Users", permission: "view_users" },
];

function EditModal({ cat, onSave, onClose }) {
  const [name, setName] = useState(cat.name);
  const [description, setDescription] = useState(cat.description);

  async function handleSave() {
    const res = await fetch(`${API}/${cat.id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, description }),
    });
    if (res.ok) {
      onSave(await res.json());
    }
  }

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <h2>Edit Cat</h2>
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Name"
        />
        <textarea
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="Description"
        />
        <div className="modal-actions">
          <button className="btn-secondary" onClick={onClose}>
            Cancel
          </button>
          <button className="btn-primary" onClick={handleSave}>
            Save
          </button>
        </div>
      </div>
    </div>
  );
}

function CatCard({ cat, onDelete, onUpdate }) {
  const [editing, setEditing] = useState(false);

  async function handleDelete() {
    await fetch(`${API}/${cat.id}`, { method: "DELETE" });
    onDelete(cat.id);
  }

  const by = cat.created_by;
  // The creator's colour, as it was when the cat was made, borders the card.
  const style = cat.border_colour
    ? { border: `6px solid ${cat.border_colour}` }
    : undefined;

  return (
    <div className="card" style={style}>
      <img src={cat.image_url} alt={cat.name} />
      <div className="card-body">
        <h3>{cat.name}</h3>
        <p>{cat.description || <em>No description</em>}</p>
        <div className="created-by" title={by.description || undefined}>
          {by.avatar_url && <img className="avatar" src={by.avatar_url} alt="" />}
          <span>
            Created by <strong>{by.username}</strong>
            {cat.visibility === "seers" && " (cat seers only)"}
          </span>
        </div>
        <div className="card-actions">
          <button className="btn-secondary" onClick={() => setEditing(true)}>
            Edit
          </button>
          <button className="btn-danger" onClick={handleDelete}>
            Delete
          </button>
        </div>
      </div>
      {editing && (
        <EditModal
          cat={cat}
          onSave={(updated) => {
            onUpdate(updated);
            setEditing(false);
          }}
          onClose={() => setEditing(false)}
        />
      )}
    </div>
  );
}

// Top-right: who you are, or the login form. Everything here is dark text on a
// light ground (the robot reads the screen by text, and it can't read white on
// a coloured button), and the form fields are labelled so a click on the label
// text focuses the field.
function UserBar({ user, onMe, onProfile }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);

  async function handleLogin(e) {
    e.preventDefault();
    setError(null);
    const res = await fetch("/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    const body = await res.json();
    if (res.ok) {
      setUsername("");
      setPassword("");
      onMe(body);
    } else {
      setError(body.error || "Login failed");
    }
  }

  async function handleLogout() {
    const res = await fetch("/api/logout", { method: "POST" });
    onMe(await res.json());
  }

  return (
    <div className="user-bar">
      {user ? (
        <>
          <span className="user-name">
            Signed in as <strong>{user.username}</strong> ({user.role})
          </span>
          <button className="btn-light" onClick={onProfile}>
            Modify profile
          </button>
          <button className="btn-light" onClick={handleLogout}>
            Log out
          </button>
        </>
      ) : (
        <form onSubmit={handleLogin}>
          <span className="user-name">Not signed in</span>
          <label className="field">
            <span>Username</span>
            <input value={username} onChange={(e) => setUsername(e.target.value)} />
          </label>
          <label className="field">
            <span>Password</span>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
          <button type="submit" className="btn-light">
            Log in
          </button>
          {error && <span className="error-inline">{error}</span>}
        </form>
      )}
    </div>
  );
}

function GalleryPage({ permissions }) {
  const canShow = permissions.includes("cat_shower");
  const [catName, setCatName] = useState("");
  const [visibility, setVisibility] = useState("everyone");
  const [cats, setCats] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const loadCats = useCallback(async () => {
    const res = await fetch(API);
    setCats(res.ok ? await res.json() : []);
  }, []);

  useEffect(() => {
    loadCats();
  }, [loadCats]);

  async function addRandomCat() {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(API, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: catName, visibility: canShow ? visibility : "everyone" }),
      });
      if (!res.ok) throw new Error("Failed to fetch cat");
      const cat = await res.json();
      setCats((prev) => [cat, ...prev]);
      setCatName("");
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  function handleDelete(id) {
    setCats((prev) => prev.filter((c) => c.id !== id));
  }

  function handleUpdate(updated) {
    setCats((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
  }

  return (
    <>
      <h1>Cat Gallery</h1>
      <div className="toolbar">
        <button className="btn-primary" onClick={addRandomCat} disabled={loading}>
          {loading ? "Loading..." : "+ Add Random Cat"}
        </button>
        {/* After the button in tab order: the hello-cats demo tabs straight to it. */}
        <label className="field">
          <span>Cat name</span>
          <input value={catName} onChange={(e) => setCatName(e.target.value)} />
        </label>
        {canShow && (
          <label className="field">
            <span>Who can see it</span>
            <select value={visibility} onChange={(e) => setVisibility(e.target.value)}>
              <option value="everyone">Everyone</option>
              <option value="seers">Cat seers only</option>
            </select>
          </label>
        )}
      </div>
      {error && <p className="error">{error}</p>}
      {cats.length === 0 ? (
        <p className="empty">No cats yet. Add one!</p>
      ) : (
        <div className="gallery">
          {cats.map((cat) => (
            <CatCard
              key={cat.id}
              cat={cat}
              onDelete={handleDelete}
              onUpdate={handleUpdate}
            />
          ))}
        </div>
      )}
    </>
  );
}

// "Modify my profile": a picture, a few words about yourself and, for cat
// colourers, the colour that borders the cats you create. Labels are clicked by
// the robot to focus a field; the picture button opens the browser's file chooser.
function ProfilePage({ onProfile, onBack }) {
  const [profile, setProfile] = useState(null);
  const [description, setDescription] = useState("");
  const [colour, setColour] = useState("");
  const [notice, setNotice] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    const res = await fetch("/api/profile");
    if (res.ok) {
      const p = await res.json();
      setProfile(p);
      setDescription(p.description);
      setColour(p.colour);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function handleSave(e) {
    e.preventDefault();
    setNotice(null);
    setError(null);
    const res = await fetch("/api/profile", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ description, colour }),
    });
    const body = await res.json().catch(() => ({}));
    if (res.ok) {
      setProfile(body);
      setNotice("Profile saved");
      onProfile();
    } else {
      setError(body.error || "That didn't work");
    }
  }

  async function handlePicture(e) {
    const file = e.target.files[0];
    e.target.value = "";
    if (!file) return;
    setNotice(null);
    setError(null);
    const form = new FormData();
    form.append("picture", file);
    const res = await fetch("/api/profile/picture", { method: "POST", body: form });
    const body = await res.json().catch(() => ({}));
    if (res.ok) {
      setProfile(body);
      setNotice("Picture uploaded");
      onProfile();
    } else {
      setError(body.error || "That didn't work");
    }
  }

  if (!profile) return <h1>My Profile</h1>;

  return (
    <>
      <h1>My Profile</h1>
      <form className="panel profile" onSubmit={handleSave}>
        <div className="profile-picture">
          {profile.avatar_url ? (
            <img className="avatar-large" src={profile.avatar_url} alt="Your picture" />
          ) : (
            <div className="avatar-large avatar-empty">No picture</div>
          )}
          {/* a visible button over a hidden file input, so the chooser opens on a click */}
          <label className="btn-light file-button">
            <span>Choose picture</span>
            <input type="file" accept="image/*" onChange={handlePicture} hidden />
          </label>
        </div>
        <label className="field stacked">
          <span>About me</span>
          <textarea
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            maxLength={500}
          />
        </label>
        {profile.can_colour && (
          <label className="field stacked">
            <span>Cat border colour</span>
            <select value={colour} onChange={(e) => setColour(e.target.value)}>
              <option value="">No colour</option>
              {profile.colours.map((c) => (
                <option key={c.name} value={c.value}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
        )}
        <button type="submit" className="btn-light">
          Save profile
        </button>
      </form>
      {/* a plain, uniquely worded way back: the browser's own tab title also says "Gallery" */}
      <p className="profile-back">
        <button type="button" className="btn-light" onClick={onBack}>
          Back to the cats
        </button>
      </p>
      {notice && <p className="notice">{notice}</p>}
      {error && <p className="error">{error}</p>}
    </>
  );
}

function LitterBoxPage() {
  const [boxes, setBoxes] = useState([]);

  useEffect(() => {
    fetch("/api/litter-box")
      .then((r) => (r.ok ? r.json() : { boxes: [] }))
      .then((b) => setBoxes(b.boxes));
  }, []);

  return (
    <>
      <h1>Litter Box Room</h1>
      <ul className="panel boxes">
        {boxes.map((b) => (
          <li key={b.name}>
            {b.name}: {b.status}
          </li>
        ))}
      </ul>
    </>
  );
}

// Roles are pre-cooked, so assigning one is picking it from a list. The
// select sits in a label ("Role") so the robot can click the word to focus it.
function UsersPage({ me, permissions }) {
  const canManage = permissions.includes("manage_users");
  const canAssign = permissions.includes("manage_privileges");
  const [users, setUsers] = useState([]);
  const [roles, setRoles] = useState([]);
  const [name, setName] = useState("");
  const [secret, setSecret] = useState("");
  const [notice, setNotice] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    const res = await fetch("/api/users");
    if (res.ok) {
      const body = await res.json();
      setUsers(body.users);
      setRoles(body.roles.map((r) => r.name));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Run a request; show its notice on success or the server's error on failure.
  async function act(request, message) {
    setNotice(null);
    setError(null);
    const res = await request;
    if (res.ok) {
      setNotice(message);
      load();
    } else {
      const body = await res.json().catch(() => ({}));
      setError(body.error || "That didn't work");
    }
  }

  function handleCreate(e) {
    e.preventDefault();
    const username = name.trim();
    act(
      fetch("/api/users", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password: secret }),
      }),
      `Created user ${username}`
    ).then(() => {
      setName("");
      setSecret("");
    });
  }

  function handleRole(u, role) {
    act(
      fetch(`/api/users/${u.id}/role`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ role }),
      }),
      `Updated: ${u.username} is now ${role}`
    );
  }

  function handleDelete(u) {
    act(fetch(`/api/users/${u.id}`, { method: "DELETE" }), `Deleted user ${u.username}`);
  }

  const meId = me ? me.id : null;

  return (
    <>
      <h1>Manage Users</h1>
      {canManage && (
        <form className="panel create-user" onSubmit={handleCreate}>
          <label className="field stacked">
            <span>Name for new user</span>
            <input value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="field stacked">
            <span>Initial secret</span>
            <input
              type="password"
              value={secret}
              onChange={(e) => setSecret(e.target.value)}
            />
          </label>
          <button type="submit" className="btn-light">
            Create user
          </button>
        </form>
      )}
      {notice && <p className="notice">{notice}</p>}
      {error && <p className="error">{error}</p>}
      <ul className="panel user-list">
        {users.map((u) => (
          <li key={u.id} className="user-row">
            <span className="user-row-name">{u.username}</span>
            {canAssign && u.id !== meId ? (
              <label className="field">
                <span>Role</span>
                <select value={u.role} onChange={(e) => handleRole(u, e.target.value)}>
                  {roles.map((r) => (
                    <option key={r} value={r}>
                      {r}
                    </option>
                  ))}
                </select>
              </label>
            ) : (
              <span className="role-text">({u.role})</span>
            )}
            {canManage && u.id !== meId && (canAssign || u.role !== "admin") && (
              <button className="btn-light-danger" onClick={() => handleDelete(u)}>
                Delete
              </button>
            )}
          </li>
        ))}
      </ul>
    </>
  );
}

// A list page (relays, runners or team events) backed by the roster API.
function RosterPage({ title, path, nameLabel, detailLabel, withWhen, permissions }) {
  const [items, setItems] = useState([]);
  const [name, setName] = useState("");
  const [detail, setDetail] = useState("");
  const [when, setWhen] = useState("");
  const [error, setError] = useState(null);
  const canManage = permissions.includes("manage_roster");

  const load = useCallback(() => {
    fetch(`/api/${path}`)
      .then((r) => r.json())
      .then(setItems);
  }, [path]);
  useEffect(load, [load]);

  async function handleAdd(e) {
    e.preventDefault();
    setError(null);
    const r = await fetch(`/api/${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, detail, when }),
    });
    if (!r.ok) {
      setError((await r.json()).error || "Could not add");
      return;
    }
    setName("");
    setDetail("");
    setWhen("");
    load();
  }

  async function handleDelete(id) {
    await fetch(`/api/roster/${id}`, { method: "DELETE" });
    load();
  }

  return (
    <>
      <h1>{title}</h1>
      {canManage && (
        <form className="panel" onSubmit={handleAdd}>
          <label className="field stacked">
            <span>{nameLabel}</span>
            <input value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="field stacked">
            <span>{detailLabel}</span>
            <input value={detail} onChange={(e) => setDetail(e.target.value)} />
          </label>
          {withWhen && (
            <label className="field stacked">
              <span>When</span>
              <input value={when} onChange={(e) => setWhen(e.target.value)} />
            </label>
          )}
          <button type="submit" className="btn-light">
            Add
          </button>
        </form>
      )}
      {error && <p className="error">{error}</p>}
      {items.length === 0 && <p className="notice">Nothing here yet.</p>}
      <ul className="panel user-list">
        {items.map((i) => (
          <li key={i.id} className="user-row">
            <span className="user-row-name">{i.name}</span>
            <span className="role-text">
              {[i.when, i.detail].filter(Boolean).join(" · ")}
            </span>
            {canManage && (
              <button className="btn-light-danger" onClick={() => handleDelete(i.id)}>
                Delete
              </button>
            )}
          </li>
        ))}
      </ul>
    </>
  );
}

function ContactPage({ me, permissions }) {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [body, setBody] = useState("");
  const [notice, setNotice] = useState(null);
  const [error, setError] = useState(null);
  const [messages, setMessages] = useState([]);
  const canRead = permissions.includes("view_messages");

  const load = useCallback(() => {
    if (canRead)
      fetch("/api/contact/messages")
        .then((r) => r.json())
        .then(setMessages);
  }, [canRead]);
  useEffect(load, [load]);

  async function handleSend(e) {
    e.preventDefault();
    setNotice(null);
    setError(null);
    const r = await fetch("/api/contact", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, email, body }),
    });
    if (!r.ok) {
      setError((await r.json()).error || "Could not send");
      return;
    }
    setBody("");
    setNotice("Thanks! Your message was sent to the team.");
    load();
  }

  return (
    <>
      <h1>Contact</h1>
      <form className="panel" onSubmit={handleSend}>
        <label className="field stacked">
          <span>Your name</span>
          <input
            value={name}
            placeholder={me ? me.username : ""}
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <label className="field stacked">
          <span>Email</span>
          <input value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label className="field stacked">
          <span>Message</span>
          <textarea value={body} onChange={(e) => setBody(e.target.value)} />
        </label>
        <button type="submit" className="btn-light">
          Send
        </button>
      </form>
      {notice && <p className="notice">{notice}</p>}
      {error && <p className="error">{error}</p>}
      {canRead && (
        <>
          <h2>Messages</h2>
          <ul className="panel user-list">
            {messages.map((m) => (
              <li key={m.id} className="user-row">
                <span className="user-row-name">{m.name || "Anonymous"}</span>
                <span className="role-text">
                  {m.email} {m.body}
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}

const ROSTER_PAGES = {
  relays: {
    title: "Relays",
    path: "relays",
    nameLabel: "Relay",
    detailLabel: "Legs / lineup",
  },
  runners: {
    title: "Runners",
    path: "runners",
    nameLabel: "Runner",
    detailLabel: "Pace / notes",
  },
  events: {
    title: "Team Events",
    path: "team-events",
    nameLabel: "Event",
    detailLabel: "Where / notes",
    withWhen: true,
  },
};

export default function App() {
  const [devMode, setDevMode] = useState(false);
  const [me, setMe] = useState({ user: null, permissions: [] });
  const [view, setView] = useState("relays");

  useEffect(() => {
    fetch("/api/config")
      .then((r) => r.json())
      .then((c) => setDevMode(!!c.dev_mode));
    fetch("/api/me")
      .then((r) => r.json())
      .then(setMe);
  }, []);

  useEffect(() => {
    document.body.classList.toggle("dev-mode", devMode);
  }, [devMode]);

  // Logging in or out always lands on the first page.
  function handleMe(next) {
    setMe(next);
    setView("relays");
  }

  // You only see that a pane exists if your role allows it; Profile needs a login.
  const allowed = VIEWS.filter((v) =>
    v.login ? !!me.user : me.permissions.includes(v.permission)
  );
  const onProfile = view === "profile" && !!me.user;
  const current = onProfile ? null : allowed.find((v) => v.id === view) || allowed[0];
  const refreshMe = () =>
    fetch("/api/me")
      .then((r) => r.json())
      .then(setMe);

  return (
    <>
      {devMode && <div className="dev-badge">DEV MODE</div>}
      <header className="topbar">
        <nav className="tabs">
          {allowed.map((v) => (
            <button
              key={v.id}
              className={
                "tab" +
                ((current && current.id === v.id) || (onProfile && v.id === "profile")
                  ? " active"
                  : "")
              }
              onClick={() => setView(v.id)}
            >
              {v.label}
            </button>
          ))}
        </nav>
        <UserBar user={me.user} onMe={handleMe} onProfile={() => setView("profile")} />
      </header>
      {onProfile && <ProfilePage onProfile={refreshMe} onBack={() => setView("relays")} />}
      {current && ROSTER_PAGES[current.id] && (
        <RosterPage
          key={current.id + (me.user ? me.user.id : "visitor")}
          {...ROSTER_PAGES[current.id]}
          permissions={me.permissions}
        />
      )}
      {current && current.id === "contact" && (
        <ContactPage key={me.user ? me.user.id : "visitor"} me={me.user} permissions={me.permissions} />
      )}
      {/* keyed by user: who you are decides which cats you see */}
      {current && current.id === "gallery" && (
        <GalleryPage key={me.user ? me.user.id : "visitor"} permissions={me.permissions} />
      )}
      {current && current.id === "litter" && <LitterBoxPage />}
      {current && current.id === "users" && (
        <UsersPage me={me.user} permissions={me.permissions} />
      )}
    </>
  );
}
