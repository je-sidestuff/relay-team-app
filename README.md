# relay-team-app
A simple v1 of a relay team management and coordination webapp.

Built on [simple-flask-react-base](https://github.com/je-sidestuff/simple-flask-react-base) (Flask backend, React/Vite frontend); the sample cat gallery is still in place and will be replaced with the relay team features.

## Usage

```
make build   # create backend venv, install deps, build the frontend
make run     # start the backend (sqlite, :5000) and the frontend dev server (:3000)
make test    # run backend tests
```

## Management

This app is managed through its external repo,
[relay-team-app-ufa-management](https://github.com/je-sidestuff/relay-team-app-ufa-management),
which declares how a United Federation of Agents local-representative runs it.
