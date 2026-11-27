# relay-team-app
A simple v1 of a relay team management and coordination webapp.

Built on [simple-flask-react-base](https://github.com/je-sidestuff/simple-flask-react-base) (Flask backend, React/Vite frontend); the sample cat gallery is still in place and will be replaced with the relay team features.

## Pages, logins and roles

Top-level pages: Relays, Runners, Team Events, Profile (needs a login) and
Contact. Logins, roles and the sqlite database come from the base. Roles are
sets of permissions in `backend/users.py`; the new `coach` role can add and
delete relays, runners and events and read Contact messages. In dev mode
(the default) `testcoach/coachsecret`, `testuser/bigsecret` and
`devadmin/adminsecret` are seeded. The cat gallery is still there, after the
new tabs.

## Usage

```
make build   # create backend venv, install deps, build the frontend
make run     # start the backend (sqlite, :5100) and the frontend dev server (:3100)
make test    # run backend tests
```

## Management

This app is managed through its external repo,
[relay-team-app-ufa-management](https://github.com/je-sidestuff/relay-team-app-ufa-management),
which declares how a United Federation of Agents local-representative runs it.
