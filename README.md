# OrbitIndex — Expert Finder

A Flask application for collecting publicly listed experts from event pages, saving them to SQLite, and browsing the collection in a responsive dashboard.

## Architecture

- `app.py` provides the Flask routes and server-rendered pages.
- `scraper.py` fetches public HTML and extracts speaker records using the Python standard library.
- `storage.py` stores records in SQLite.
- `templates/` and `static/` contain the UI.
- Gunicorn serves the app in the Linux container; SQLite data is stored in `/data`.
- Docker Compose defines the service and a persistent named volume for its database.

The app's only third-party runtime dependency is Flask. Gunicorn is the production WSGI server used in Linux containers; it is conditionally skipped on Windows. The scraper, database layer, and tests otherwise use Python's standard library.

## Run without Docker

Python 3.10 or newer is required. From this directory:

```sh
python -m venv .venv
# Activate the virtual environment for your shell.
python -m pip install -r requirements.txt
python app.py
```

Open <http://127.0.0.1:5000>. The default form URL is the Space Foundation “State of Space” event page. Live collection requires internet access.

## Container build and verification

GitHub Actions runs on a GitHub-hosted Ubuntu runner. For pushes to `main`, it installs dependencies, runs the unit tests, builds the Docker image, starts the container, and checks that the home page responds over HTTP. Only after those checks pass does it publish the image to the private GitHub Container Registry package associated with this repository.

The image uses Python 3.13 slim, runs as a non-root user, and includes a container health check. `compose.yaml` mounts a named volume at `/data`, so SQLite data persists when the service is replaced. To run the service on a container host with Docker Compose installed:

```sh
docker compose up --build
```

Then open <http://127.0.0.1:5000>. Stop it with `docker compose down`; the named database volume is retained. The GitHub Actions workflow is the authoritative container build and HTTP smoke test for this submission.

## Configuration and data

- `EXPERTS_DATABASE` controls the SQLite file path; the container sets it to `/data/experts.sqlite3`.
- `FLASK_SECRET_KEY` may be set to a stable, deployment-specific secret. If unset, the app generates a random key when it starts.
- Do not commit `.env` files, database files, or credentials. They are excluded by `.gitignore` and `.dockerignore`.

The app does not include authentication or multi-user access controls. The source page must return speaker details in server-rendered HTML; JavaScript-only pages are not supported. Requests use HTTP(S), reject non-public addresses and redirects, have a timeout, and are limited to 2 MB. YouTube metadata and transcripts are entered manually.

## Collection behavior

- **Retain & add** keeps the existing collection and ignores duplicate name/organization pairs.
- **Replace collection** uses a transaction. Failed fetches or saves leave existing data intact.
- Pages with no matching speakers do not modify saved data.
- Expert pages show their name, role, organization, and source page; YouTube details can be saved manually.
- The form accepts 1–100 experts per page (default 12).

## Tests

```sh
python -m unittest discover -s tests -v
```

Tests use local fictional fixtures and do not scrape the live website.
