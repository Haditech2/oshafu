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

After the database is provisioned, run `python manage.py migrate` against that
database before using the deployed site. Do not run `seed_demo` against a
production database; it creates accounts with a shared demo password.
