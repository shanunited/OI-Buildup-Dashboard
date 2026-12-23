# Deployment and Logging Record

> Historical record from September 2026. Its SQLite paths and commands are
> superseded by the PostgreSQL deployment described in
> `README_Oracle_VM_Upstox_Deployment.md`.

## 2026-10-21 PostgreSQL cutover

The live VM application at `/opt/upstox-oi-dashboard` uses PostgreSQL 18,
database `upstox_oi_dev`, role `oi_app`, and `DATABASE_URL` in its ignored
`.env`. The collector and dashboard services both use PostgreSQL. The schema
was created fresh; historical SQLite rows were not imported. The old SQLite
file remains only as a rollback artifact.

Original entry: 2026-09-30

## What changed today

### Database migration

- Replaced PostgreSQL persistence with a local SQLite database.
- Removed the `psycopg2-binary` requirement and all PostgreSQL-specific
  connection, migration, and upsert code.
- SQLite is configured through `DATABASE_PATH`; the default is
  `upstox_oi.db` in the project directory.
- Snapshot timestamps retain the `Asia/Kolkata` timezone when read from
  SQLite.
- Updated `.env.example`, the main README, collector text, and database tests.

### Fresh-VM deployment files

- Added `requirements.oracle-vm.txt` for a clean Ubuntu/OCI installation.
- Added `README_Oracle_VM_Upstox_Deployment.md` with installation, service,
  network, restart, and backup instructions.

### Oracle Cloud VM deployment

The project was copied to:

```text
/home/ubuntu/OI-Buildup-Dashboard
```

The VM is Ubuntu and uses this local SQLite database path:

```text
/home/ubuntu/OI-Buildup-Dashboard/data/upstox_oi.db
```

Completed on the VM:

- Installed `python3`, `python3-venv`, and `python3-pip`.
- Created `/home/ubuntu/OI-Buildup-Dashboard/.venv`.
- Installed packages from `requirements.oracle-vm.txt`.
- Created `.env` with owner-only permissions (`0600`).
- Created `data/` with owner-only permissions (`0700`).
- Ran `python test_database.py` successfully.
- Created these systemd units, currently disabled:
  - `upstox-collector.service`
  - `upstox-dashboard.service`

The units are deliberately disabled until a valid Upstox token is placed in
`.env`.

## Runtime logs

The collector and dashboard log to systemd's journal. Follow the live logs:

```bash
sudo journalctl -u upstox-collector -f
sudo journalctl -u upstox-dashboard -f
```

Review today’s logs:

```bash
sudo journalctl -u upstox-collector --since today
sudo journalctl -u upstox-dashboard --since today
```

Check service health:

```bash
sudo systemctl status upstox-collector
sudo systemctl status upstox-dashboard
```

## Start after adding the token

Edit the environment file without sharing its token publicly:

```bash
nano /home/ubuntu/OI-Buildup-Dashboard/.env
```

Set at least:

```dotenv
UPSTOX_ACCESS_TOKEN=your_current_token
DATABASE_PATH=/home/ubuntu/OI-Buildup-Dashboard/data/upstox_oi.db
```

Then enable and start both services:

```bash
sudo systemctl enable --now upstox-collector upstox-dashboard
```

## Routine operations

Restart after a token or code update:

```bash
sudo systemctl restart upstox-collector upstox-dashboard
```

Stop both services:

```bash
sudo systemctl stop upstox-collector upstox-dashboard
```

Back up SQLite only after stopping the collector, then restart it:

```bash
sudo systemctl stop upstox-collector
cp /home/ubuntu/OI-Buildup-Dashboard/data/upstox_oi.db /home/ubuntu/OI-Buildup-Dashboard/data/upstox_oi.$(date +%F).db
sudo systemctl start upstox-collector
```

For external dashboard access, add a restricted TCP/8501 ingress rule in the
Oracle Cloud security list or network security group. Prefer an HTTPS reverse
proxy before making the dashboard broadly public.
