"""
Django settings for the Vigil project.

All sensitive values (SECRET_KEY, DATABASE_URL, ...) are read from a `.env`
file in the project root. The variables are listed in README.md (Setup, step 3).
The `.env` file itself is never committed to Git.
"""

import os
import sys
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Load variables from the .env file into os.environ.
load_dotenv(BASE_DIR / ".env")


def env(name, default=None, required=False):
    """Read a setting from the environment, failing loudly if it is required but missing."""
    value = os.environ.get(name, default)
    if required and not value:
        raise ImproperlyConfigured(f"Missing required environment variable: {name} (see README, step 3)")
    return value


# `python manage.py test` runs on a local SQLite database by default, so the
# tests are fast and never need the Supabase connection (PD2 issue ISS-04).
# Set TEST_ON_POSTGRES=True in .env to run them against DATABASE_URL instead.
TESTING = len(sys.argv) > 1 and sys.argv[1] == "test"
TEST_ON_POSTGRES = env("TEST_ON_POSTGRES", "False").lower() in ("1", "true", "yes")


# --- Core security settings ---------------------------------------------------

SECRET_KEY = env("SECRET_KEY", "test-only-secret-key" if TESTING else None, required=True)
DEBUG = env("DEBUG", "False").lower() in ("1", "true", "yes")
ALLOWED_HOSTS = [h.strip() for h in env("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in env("CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]

# --- Deployment on Vercel -------------------------------------------------------
# Vercel sets VERCEL=1 and the deployment's domains in these variables, so the
# site works on its *.vercel.app address without editing ALLOWED_HOSTS by hand.
ON_VERCEL = bool(os.environ.get("VERCEL"))
for name in ("VERCEL_PROJECT_PRODUCTION_URL", "VERCEL_BRANCH_URL", "VERCEL_URL"):
    host = os.environ.get(name)
    if host and host not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(host)
        CSRF_TRUSTED_ORIGINS.append(f"https://{host}")

# Vercel ends HTTPS at its proxy and forwards plain HTTP with X-Forwarded-Proto.
# Trusting that header makes request.is_secure() true on the live site, which the
# Device GPS check (trips/views.py -> _gps_allowed) and secure cookies rely on.
if ON_VERCEL or env("TRUST_X_FORWARDED_PROTO", "False").lower() in ("1", "true", "yes"):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
if ON_VERCEL:
    # The live site is HTTPS-only: redirect plain http and tell browsers to remember that for a year.
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365


# --- Applications ---------------------------------------------------------------

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Project apps
    "accounts",
    "dashboards",
    "trips",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",  # serves static files when DEBUG=False outside Vercel's CDN
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",  # CSRF protection for every POST form
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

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
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


# --- Database: PostgreSQL (Supabase) -------------------------------------------
# DATABASE_URL looks like: postgresql://USER:PASSWORD@HOST:PORT/DBNAME
# The running site always uses PostgreSQL; SQLite is only used by the test runner.

if TESTING and not TEST_ON_POSTGRES:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "test-db.sqlite3"}}
else:
    DATABASES = {
        "default": dj_database_url.parse(
            env("DATABASE_URL", required=True),
            # Serverless functions on Vercel don't keep idle connections, so close them after each request there.
        conn_max_age=0 if ON_VERCEL else 60,
        conn_health_checks=True,
            ssl_require=env("DB_SSL_REQUIRE", "True").lower() in ("1", "true", "yes"),
        )
    }
    if not DATABASES["default"]["ENGINE"].endswith("postgresql"):
        raise ImproperlyConfigured("DATABASE_URL must point to a PostgreSQL database.")


# --- Authentication -----------------------------------------------------------

# Custom user model with a role, contact number and profile photo (accounts/models.py).
AUTH_USER_MODEL = "accounts.User"

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "dashboards:home"  # dashboards:home sends each user to their role's dashboard
LOGOUT_REDIRECT_URL = "accounts:login"

# Django hashes passwords with PBKDF2-SHA256 by default; these validators enforce strong passwords.
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Log the user out when the browser closes, and after 2 weeks at most.
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
X_FRAME_OPTIONS = "DENY"


# --- Internationalization -----------------------------------------------------

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Manila"
USE_I18N = True
USE_TZ = True


# --- Static and media files ---------------------------------------------------

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# Uploaded profile photos are stored in the database (accounts/storage.py), because
# Vercel's filesystem is read-only and files saved on it would disappear.
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
STORAGES = {
    "default": {"BACKEND": "accounts.storage.DatabaseStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# --- Logging ------------------------------------------------------------------
# Errors (including the details of a 500 page) go to the console, which Vercel shows under Logs.

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"django": {"handlers": ["console"], "level": env("DJANGO_LOG_LEVEL", "WARNING")}},
}

