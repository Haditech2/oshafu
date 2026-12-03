# CertChain

A Django-based academic certificate verification system backed by a
tamper-evident SHA-256 proof-of-work ledger.

## Quick start on Windows

1. Double-click `setup_demo.bat` once to install Django, apply migrations, and
   create demo data.
2. Double-click `run_server.bat`.
3. Open <http://127.0.0.1:8000/>.

You can also run the commands manually:

```powershell
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

## Demo accounts

All demo accounts use the password `CertChain-demo-2026`.

- Administrator: `admin@certchain.local`
- Registrar: `registrar@certchain.local`
- Student: `student@certchain.local`
- Verifier: `verifier@certchain.local`

The registrar account can issue and revoke certificates. The seeded student
owns the sample certificate. Public certificate verification does not require
an account.

## Validation

Run the complete test suite with:

```powershell
python manage.py test
```

## Deploying to Vercel

Import this GitHub repository into Vercel. Vercel detects the Django app and
collects static files during its build.

In the Vercel project settings, add these environment variables:

- `DJANGO_SECRET_KEY`: a new, long, randomly generated secret key.
- `DJANGO_DEBUG`: `0`.
- `DJANGO_ALLOWED_HOSTS`: your Vercel domain, for example
  `oshafu.vercel.app` (include any preview domains you use).
- `DATABASE_URL`: a managed PostgreSQL connection string. Vercel's filesystem
  is not persistent, so the local SQLite database is only suitable for
  development.

After the database is provisioned, the schema is applied automatically during
the Vercel build (`vercel.json` runs `migrate`). You still need to create the
administrator **against that database** before using the deployed site: the
local SQLite data is not copied to Neon, so a deployed app has no accounts.
Easiest on Windows:

```powershell
powershell -ExecutionPolicy Bypass -File .\deploy_setup.ps1
```

Paste the Neon `DATABASE_URL` (Neon dashboard → Connect → copy the connection
string) when prompted, then the admin email and password. The script runs
`migrate` and `create_admin`, which is safe for production.

You can also run the two steps manually:

```powershell
$env:DATABASE_URL = "postgresql://..."
python manage.py migrate
python manage.py create_admin --email you@example.com
```

Do not run `seed_demo` against a production database; it creates accounts with
a shared demo password.

### Troubleshooting the deployed site

- **Login returns 500 / `relation "accounts_user" does not exist`**: the
  migrations were not applied to Neon. Run `deploy_setup.ps1` above.
- **Login says the email/password is wrong**: no superuser exists in Neon yet.
  Run `python manage.py create_admin --email you@example.com` against it.
- **400 Invalid HTTP_HOST**: deployment URLs are accepted automatically
  (`.vercel.app`); for a custom domain add it to `DJANGO_ALLOWED_HOSTS`.
