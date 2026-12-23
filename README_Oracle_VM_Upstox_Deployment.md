# Oracle VM deployment: Upstox OI Dashboard

The live application is in `/opt/upstox-oi-dashboard` on the Ubuntu VM. It uses
PostgreSQL 18 on `127.0.0.1:5432` and runs two systemd services:
`upstox-collector` and `upstox-dashboard`.

## Database

The application role `oi_app` owns `upstox_oi_dev`. The ignored `.env` in the
application directory contains `DATABASE_URL` in this form:

```dotenv
DATABASE_URL=postgresql+psycopg2://oi_app:<PASSWORD>@127.0.0.1:5432/upstox_oi_dev
```

The password belongs only in `.env` (mode `0600`) or a secret manager. The
PostgreSQL driver is supplied by `requirements.oracle-vm.txt`. The application
creates these tables and their indexes on first start: `instruments`,
`futures_snapshots`, and `option_snapshots`.

The October 2026 cutover began with empty PostgreSQL tables. No historical
SQLite rows were imported. The old `upstox_oi.db` file is retained on the VM
as a rollback artifact; it is no longer the active data store.

To connect interactively on the VM:

```bash
psql -h 127.0.0.1 -U oi_app -d upstox_oi_dev
```

## Install or update application dependencies

```bash
cd /opt/upstox-oi-dashboard
.venv/bin/python -m pip install -r requirements.oracle-vm.txt
```

The database URL must be set before starting either service. A missing or
SQLite `DATABASE_URL` raises a configuration error instead of silently creating
a local database file.

The dashboard is served by FastAPI with bundled HTML, CSS, and vanilla
JavaScript. Install the repository's `upstox-dashboard.service` at
`/etc/systemd/system/upstox-dashboard.service`, then reload systemd and restart
the service. Its launcher is:

```ini
ExecStart=/opt/upstox-oi-dashboard/.venv/bin/python -m uvicorn api.server:app --host 0.0.0.0 --port 8501
```

The HTTPS reverse proxy also points at port 8501. The dashboard
uses the existing `DASHBOARD_*` login settings and keeps the Upstox token on
the server. The old `app.py` remains available through
`requirements.streamlit-legacy.txt` for rollback; it is not the primary service.

## Verify the database layer

Run these from `/opt/upstox-oi-dashboard` after configuring `.env`:

```bash
.venv/bin/python test_database.py
.venv/bin/python test_collector.py
.venv/bin/python test_backfill.py
.venv/bin/python verify_live_api.py
```

The database tests write uniquely named sample rows and remove them when successful.
`verify_live_api.py` is read-only and requires a valid Upstox token plus current
PostgreSQL snapshots. To check a normal collector cycle during
market hours, use `.venv/bin/python collector.py --once`. Outside the market
session it exits without collecting.

The legacy `test_historical_oi.py` also checks Streamlit/Plotly chart code.
Install `requirements.streamlit-legacy.txt` only if you need that rollback test.

## Services and logs

### GitHub Actions CI/CD

The workflow `.github/workflows/ci-cd.yml` runs on pull requests to `main`
and pushes to `main`. Tests run on an isolated GitHub-hosted Ubuntu runner
with Python 3.12, a disposable PostgreSQL 18 service, mocked broker responses,
and a Chromium browser. A failed test prevents production deployment.

After a successful workflow on `main`, the VM deployment timer discovers the
tested commit through GitHub's public Actions API. The VM entrypoint
is installed at `/home/ubuntu/.local/bin/oi-dashboard-deploy.py` from
`deploy/deploy_vm.py`. It checks the current `main` SHA, serializes deployments,
backs up affected source files, updates the application, restarts affected
services, and checks the HTTP endpoint and service status. It restores the
previous source on failure. Schema updates are additive; the local backup is
a source rollback, not a database snapshot.

The production `.env`, database, virtual environment and `tracked_targets.json`
remain on the VM. The timer checks every three minutes and requires an exact
match between a successful GitHub workflow's commit and current `main`.
The public repository makes it possible to deploy without GitHub secrets.
Changes to the deployment entrypoint itself require updating its installed
copy using the administrative VM connection. Inspect deployment logs with
`sudo journalctl -u oi-dashboard-deploy.service`. A failed deployment is
recorded and held until a newer commit is available.

Check the progress and logs in the GitHub repository's Actions tab. Future
development should be committed to GitHub before deployment to avoid source
drift on the VM.

```bash
sudo systemctl status upstox-collector upstox-dashboard
sudo systemctl restart upstox-collector upstox-dashboard
sudo journalctl -u upstox-collector --since today
sudo journalctl -u upstox-dashboard --since today
```

The collector runs from the application directory with `--no-backfill` and
collects every five minutes from 09:15 through 15:40 IST, matching the NSE
equity derivatives session. The 15:40 run captures the closing quote; historical
five-minute candles have start times through 15:35. When the cash spot feed ends
at 15:30, historical futures backfill uses the last available spot close for the
15:30 and 15:35 derivatives candles and leaves spot volume empty. The dashboard listens on port
8501. Both services read the same `.env` and database. Restart them after a
code, dependency, token, or database configuration change.

The Upstox access token expires periodically. Refresh the token in the ignored
`.env` and restart both services when authentication fails.

## Backup

Create a logical PostgreSQL backup; `pg_dump` prompts for the application
role password:

```bash
pg_dump -h 127.0.0.1 -U oi_app -d upstox_oi_dev -Fc -f /home/ubuntu/backups/upstox_oi_dev.dump
```

Keep the dump outside the web application and include it in the VM backup plan.
Test restoration into a separate database before relying on it for recovery.
Do not copy the old SQLite file as a backup of new PostgreSQL data.
