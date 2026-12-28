# D.C. National Guard Command Portal — Cloudflare Edition

A Flask-based public information and staff-management portal for a fictional/community or roleplay organization. This is not an official U.S. Government or D.C. National Guard website. Use fictional/sample data only; do not collect real military, government, financial, medical, identity, or disciplinary records.

## Included features

- Public enlistment interest form with reference numbers.
- Public career postings, press releases, leadership directory, and limited personnel lookup.
- Staff login with role-based permissions.
- Personnel records and rank management.
- Restricted disciplinary case management.
- Headquarters-only staff account creation, role assignment, activation/deactivation, and audit log.
- One-time temporary staff passwords with forced password change at first login.
- CSRF protection, password hashing, secure session cookies, and administrative audit entries.

## Roles

- `hq_admin`: full access, including staff accounts, leadership, audit log, personnel, discipline, careers, and press.
- `personnel`: enlistment applications and personnel/rank management.
- `public_affairs`: career postings and press releases.
- `discipline`: disciplinary cases.
- `staff`: dashboard access only.

## Architecture

- **GitHub** stores the source code.
- **Cloudflare Workers (Python)** runs Flask.
- **Cloudflare Hyperdrive** connects the Worker to PostgreSQL.
- **Workers Static Assets** serves `static/style.css`.
- PostgreSQL remains an external managed database; Hyperdrive is a secure connection/pooling layer, not a database itself.

The binary `psycopg` dependency has been removed. The project uses the pure-Python `pg8000` driver, which Cloudflare documents as a supported PostgreSQL driver for Python Workers.

## Deploying with GitHub + Cloudflare

### 1. Create a PostgreSQL database

Create a PostgreSQL database with a provider that allows Cloudflare Hyperdrive to connect. Keep the database hostname, port, database name, username, and password available. Do not put the database URL in GitHub.

### 2. Create a Hyperdrive configuration

Install Node.js and run the following from a terminal. Replace the connection string with the one supplied by your PostgreSQL provider:

```bash
npx wrangler login
npx wrangler hyperdrive create dcng-portal-db --connection-string="postgres://USERNAME:PASSWORD@HOST:5432/DATABASE"
```

Copy the Hyperdrive `id` returned by Cloudflare.

### 3. Add the Hyperdrive ID

Open `wrangler.jsonc` and replace:

```jsonc
"id": "REPLACE_WITH_YOUR_HYPERDRIVE_ID"
```

with the actual Hyperdrive ID. Commit and push this change to GitHub.

### 4. Create the database tables and first HQ account

This is a one-time setup step. On a computer with Python 3.12+, install the project dependencies and set the PostgreSQL provider's direct connection URL as `DATABASE_URL` (not the Hyperdrive URL):

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Set these environment variables in your terminal before running the command:

- `DATABASE_URL`: direct PostgreSQL connection URL from your database provider, using `postgresql+pg8000://...` or `postgresql://...`.
- `BOOTSTRAP_ADMIN_USER`: username for the first HQ administrator.
- `BOOTSTRAP_ADMIN_PASSWORD`: unique password of at least 12 characters.
- `SECRET_KEY`: long random secret.

Then initialize the database:

```bash
flask --app app init-db
```

The command creates the tables and first HQ administrator if that username does not already exist. Keep these values private. Do not commit them to GitHub.

### 5. Set the Worker secret

From the project directory, run:

```bash
npx wrangler secret put SECRET_KEY
```

Paste a long random secret when prompted. Do not put this secret in `wrangler.jsonc` or GitHub.

### 6. Connect GitHub to Cloudflare Workers Builds

1. Sign in to the [Cloudflare dashboard](https://dash.cloudflare.com/).
2. Open **Workers & Pages** and create a Worker application.
3. Choose the GitHub connection option and authorize the repository.
4. Select this repository and the `main` production branch.
5. Configure the build/deploy command as `uv run pywrangler deploy` if the dashboard asks for a deploy command. Use the project root as the working directory.
6. Ensure the Python Worker project uses `pyproject.toml` and `wrangler.jsonc` from the repository root.
7. Deploy the Worker.

If using a local terminal instead of Workers Builds, install `uv` and Node.js, then run:

```bash
uv sync --all-groups
uv run pywrangler dev
```

To deploy manually:

```bash
uv run pywrangler deploy
```

### 7. Sign in and create staff accounts

Open the deployed `workers.dev` address and go to `/login`. Sign in with the bootstrap HQ administrator credentials. Change the password when prompted. Use **HQ Management → Staff Accounts** to create staff logins and assign roles. Temporary passwords are shown once; send them to staff privately.

## Local Flask development

For conventional local Flask development, set `DATABASE_URL` to a local or managed PostgreSQL URL and set `SECRET_KEY`, then run:

```bash
pip install -r requirements.txt
flask --app app run
```

The Cloudflare Worker entry point is `worker.py`; do not use Render's `render.yaml` or a Render deployment for this project.

## Important operational notes

- The Worker expects a Hyperdrive binding named `HYPERDRIVE` and an Assets binding named `ASSETS`, as configured in `wrangler.jsonc`.
- The PostgreSQL schema must be initialized once using the direct database URL before the portal is used.
- If you replace the PostgreSQL database or credentials, update the Hyperdrive configuration and redeploy.
- Use fictional/sample data only. Do not enter Social Security numbers, dates of birth, home addresses, real military identifiers, medical details, classified information, or real disciplinary records.
- Public personnel lookup only displays records explicitly marked public and active. Disciplinary cases are never shown publicly.
- This starter project is not a certified government information system. Before real-world use, obtain appropriate legal, privacy, security, accessibility, and organizational approval; add MFA, backups, retention controls, monitoring, and incident response. Do not represent this site as an official DCNG service.
