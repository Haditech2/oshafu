"""
Django settings for the CertChain academic certificate verification platform.

CertChain stores every issued / revoked credential as a transaction inside an
append-only, hash-linked ledger.  Tampering with any record changes the hash of
the block that holds it, which in turn invalidates every block after it.  The
chain is therefore independently verifiable by anyone with read access.
"""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# --------------------------------------------------------------------------
# Core
# --------------------------------------------------------------------------
import os
import dj_database_url
from django.core.exceptions import ImproperlyConfigured

DEBUG = os.environ.get(
    "DJANGO_DEBUG", "0" if os.environ.get("VERCEL") else "1"
) == "1"

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("Set DJANGO_SECRET_KEY when DEBUG is disabled.")
    SECRET_KEY = "django-insecure-change-me-in-production-9f2a#certchain!demo"

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get(
        "DJANGO_ALLOWED_HOSTS", "*" if DEBUG else "localhost"
    ).split(",")
    if host.strip()
]

# Vercel serves each deployment from its own *.vercel.app hostname. Accepting
# the wildcard keeps preview and deployment URLs working without having to
# edit DJANGO_ALLOWED_HOSTS for every build.
if os.environ.get("VERCEL"):
    ALLOWED_HOSTS.append(".vercel.app")
    if os.environ.get("VERCEL_URL"):
        ALLOWED_HOSTS.append(os.environ["VERCEL_URL"])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    # Local applications
    "core",
    "accounts",
    "ledger",
    "certificates",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "certchain.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.site_context",
            ],
        },
    },
]

WSGI_APPLICATION = "certchain.wsgi.application"

# --------------------------------------------------------------------------
# Database
# --------------------------------------------------------------------------
DATABASE_URL = os.environ.get("DATABASE_URL")
if DATABASE_URL:
    DATABASES = {
        "default": dj_database_url.parse(
            # serverless: close the connection after every request so the Vercel
            # function never reuses a stale Neon / PgBouncer socket
            DATABASE_URL,
            conn_max_age=0,
            conn_health_checks=True,
            ssl_require=not DEBUG,
        )
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --------------------------------------------------------------------------
# Internationalisation / static files
# --------------------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --------------------------------------------------------------------------
# Authentication
# --------------------------------------------------------------------------
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "core:home"
LOGOUT_REDIRECT_URL = "core:home"

MESSAGE_TAGS = {
    10: "info",
    20: "info",
    25: "success",
    30: "warning",
    40: "danger",
}

# --------------------------------------------------------------------------
# CertChain specific
# --------------------------------------------------------------------------
CERTCHAIN = {
    # Human readable name used across the interface.
    "SITE_NAME": "CertChain",
    "SITE_TAGLINE": "Blockchain Academic Certificate Verification",
    # Number of leading hex zeros a mined block hash must contain (proof of work).
    "POW_DIFFICULTY": 2,
    # Verification codes exclude look-alike characters (Crockford base32).
    "CODE_ALPHABET": "0123456789ABCDEFGHJKMNPQRSTVWXYZ",
    "CODE_LENGTH": 12,
}

# --------------------------------------------------------------------------
# Security (enabled automatically once DEBUG is turned off)
# --------------------------------------------------------------------------
if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

    # Accept form posts from the production domain and every Vercel preview
    # hostname. Same-origin requests already pass, so this is a safety net.
    CSRF_TRUSTED_ORIGINS = []
    for host in ALLOWED_HOSTS:
        if host == "*":
            continue
        CSRF_TRUSTED_ORIGINS.append(
            f"https://*{host}" if host.startswith(".") else f"https://{host}"
        )

# Fast password hashing keeps the test suite quick (never used outside tests).
import sys

if "test" in sys.argv:
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
