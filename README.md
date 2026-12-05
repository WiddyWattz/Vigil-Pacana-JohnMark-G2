# Vigil — GPS Speed Monitoring for Riders (IM2)

**Vigil** is a GPS-based motorcycle speed monitoring system. Riders record their trips, get a sound
and vibration alert when they go over their own speed limit, and review their riding history.
This repository is the **IM2 (Information Management 2) web application**:

- **Project Development 1 – Account Feature:** registration, login/logout, role-based dashboards, user profiles
- **Project Development 2 – Core Feature: Trip Tracking & History** (vertical slice: models → views → templates)
- **Project Development 3 – Hardening:** validation, access control, data integrity and automated tests (no new features)
- **Final increment – Deployment:** live on Vercel with the Supabase database

- **Deployment link:** **https://vigil-pacana-johnmark-g2.vercel.app**
- **GitHub repository:** https://github.com/WiddyWattz/Vigil-Pacana-JohnMark-G2
- **Final SRS:** `docs/Vigil-Pacana-JohnMark-G2-SRS.pdf`
- **Author:** John Mark P. Pacaña — Section G2
- **Stack:** Python Django (backend + templates), PostgreSQL on Supabase, Django built-in authentication, hosted on Vercel
- **Design:** black & white

## Test accounts

Test passwords only. They work on the deployed site.

| Role | Username | Email | Password |
|---|---|---|---|
| Administrator | `admin_test` | admin_test@vigil.test | `Vigil-0e9e64!` |
| Rider | `rider_test` | rider_test@vigil.test | `Vigil-29aaaf!` |

`rider_test` has sample trips with GPS readings and speed alerts. The Administrator also sees a second
rider's sample trips (`sample_rider`, which can't log in). To try live tracking on a laptop, start a
**Demo (simulated GPS)** trip. On a phone, **Device GPS** works because the site is served over HTTPS.

---

## Features

| Requirement | Where it lives |
|---|---|
| Registration with validation (required fields, email format, unique username & email, password confirmation, strong passwords) | `accounts/forms.py` → `RegistrationForm`, `accounts/views.py` → `register` |
| Password hashing (PBKDF2-SHA256, never plain text) | `user.set_password()` in `RegistrationForm.save()` |
| Login with error message for invalid credentials | `accounts/views.py` → `LoginView` (Django's built-in) |
| Logout that ends the session (POST only) | `accounts/views.py` → `LogoutView` |
| Two roles: **Administrator** and **Rider** | `accounts/models.py` → `User.Role` |
| Redirect to the right dashboard after login | `dashboards/views.py` → `home` |
| Backend role enforcement (403 for the wrong role, login redirect for guests) | `accounts/decorators.py` → `role_required` |
| Rider dashboard | `templates/dashboards/user_dashboard.html` |
| Admin dashboard + user management (search, change role, activate/deactivate) | `templates/dashboards/admin_dashboard.html`, `manage_users.html` |
| Profile view & edit (name, username, email, contact number, photo, speed limit) | `accounts/views.py` → `profile` |
| Change password | `accounts/views.py` → `change_password` |
| CSRF protection on every form | `{% csrf_token %}` + `CsrfViewMiddleware` |
| Secrets in `.env`, `DEBUG` controlled by `.env` | `config/settings.py` (variables listed in Setup, step 3) |

### Roles

| Role | How you get it | Can access |
|---|---|---|
| **Rider** | Every new registration | Rider dashboard, own profile |
| **Administrator** | `createsuperuser`, or promoted by another admin | Admin dashboard, Manage Users, own profile, Django admin (if staff) |

A rider who types `/dashboard/admin/` gets **403 Forbidden**, and an admin who types
`/dashboard/rider/` gets 403 too. Guests are redirected to the login page. The checks run on
the server (`role_required`), so hiding a link is not the only protection.

---

## Core feature: Trip Tracking & History

The main thing Vigil exists to do: **watch a rider's speed during a trip, warn them when they go over
their limit, and keep a history of every ride.**

### User flow (Rider)

1. Log in → **Start Trip** (sidebar or dashboard button).
2. Name the trip and choose **Device GPS** (phone) or **Demo (simulated GPS)** (laptop demo).
   The trip copies the rider's speed limit from their profile.
3. On the tracking page press **Start tracking**. The browser's Geolocation API reports position and
   speed; a live speedometer shows the current speed. Above the limit the card turns white, a banner
   flashes, and the phone **beeps and vibrates**.
4. Every 3 seconds the readings are sent to Django, validated, and saved. The **server** decides which
   readings become **speed alerts** (one at most every 10 s).
5. **End & save trip** → the server calculates distance, duration, and average/top speed, then opens the
   trip's detail page (speed chart, route outline, alerts).
6. **Trip History** lists every trip (search, status filter, totals). The rider can **edit** a trip's name
   and notes or **delete** it.

### Roles

| Role | In the trip feature |
|---|---|
| **Rider** | Start, track and end trips; view, edit and delete **own** trips only |
| **Administrator** | View **all** riders' trips (filter by rider) and delete any trip; cannot start trips or edit a rider's notes |

### CRUD

| Operation | Where | Who |
|---|---|---|
| Create | Start Trip form → tracking page (Trip, SpeedReadings, SpeedAlerts) | Rider |
| Read | Trip History list, trip detail page, dashboards | Rider (own), Administrator (all) |
| Update | Trip detail → **Edit** (name, notes); ending a trip updates its summary | Rider (own) |
| Delete | Trip detail → **Delete** (confirmation page) | Rider (own), Administrator (any) |

### Data model

```
User 1 ──< Trip 1 ──< SpeedReading 1 ── 0..1 SpeedAlert
                 1 ──< SpeedAlert
```

| Model | Key fields | Relationships |
|---|---|---|
| `Trip` | title, notes, status, source, speed_limit, started_at, ended_at, distance_km, duration_seconds, avg_speed_kmh, max_speed_kmh | ForeignKey → User (`rider`) |
| `SpeedReading` | recorded_at, latitude, longitude, speed_kmh, accuracy_m | ForeignKey → Trip |
| `SpeedAlert` | triggered_at, speed_kmh, speed_limit | ForeignKey → Trip, OneToOne → SpeedReading |

### Business rules and validation

- A rider can have only **one trip in progress** (form check + database `UniqueConstraint`).
- Trip name is required, 3–80 characters. Notes can be up to 500 characters.
- Each GPS reading is validated on the server: latitude −90…90, longitude −180…180, speed 0…300 km/h,
  and the time must be after the trip started and not in the future.
- A trip can't be ended with no GPS readings.
- Trip statistics are calculated **on the server** from the saved readings and can't be edited by hand.
- Riders get **404** for anyone else's trip; admins get **403** on Start Trip and Edit Trip.

### Testing on a laptop

Laptops usually have no GPS, so choose **Demo (simulated GPS)**. It plays a sample ride near Cebu IT Park
that goes over 60 km/h. The readings go through exactly the same validation, saving, and alert logic as
real GPS, and the trip is labeled **Demo** in the history. To use real GPS, open the deployed site on a phone.
Browsers only allow GPS on `https://` or `localhost`, and the deployed site is HTTPS.

---

## Project Development 3: Hardening

No new features in this increment. The trip feature and the account features were made hard to break.

| Area | What was done | Where |
|---|---|---|
| PD2 issue ISS-01 | Start Trip refuses **Device GPS** when the page is not on HTTPS or localhost (server-side check), and the tracker explains why | `trips/forms.py` → `StartTripForm.clean()`, `trips/views.py` → `_gps_allowed()` |
| PD2 issue ISS-02 | Screen Wake Lock while tracking; queued readings are saved when the page is hidden | `static/js/trip-tracker.js` |
| PD2 issue ISS-03 | Readings with accuracy worse than 100 m are skipped and never create alerts | `SpeedAlert.MAX_ACCURACY_M`, `record_readings()` |
| PD2 issue ISS-04 | Tests run on a local SQLite database: no Supabase, no `--keepdb` | `config/settings.py` |
| Error handling | Custom **404, 403, 500, 400** and CSRF-failure pages; malformed JSON returns 400 instead of crashing | `templates/*.html`, `record_readings()` |
| Access control | Every trip view requires login; roles checked in the view (`role_required`, `PermissionDenied`); other riders' trips give 404; read-only pages are GET-only, changes are POST-only | `trips/views.py`, `dashboards/views.py` |
| Data integrity | Database constraints (one active trip per rider, one reading per timestamp, valid speed/position, end after start, no negative stats); row locking (`select_for_update`) and `transaction.atomic()` for uploads, End Trip, Start Trip and Delete | `trips/models.py`, `trips/migrations/0002_hardening_constraints.py` |
| Duplicate submissions | Redirect after every POST; re-sent GPS batches are skipped; ending a trip twice is harmless | `trips/views.py` |
| Tests | 71 tests in total, 41 for the trip feature (17 of them PD3 hardening tests) | `trips/tests.py` → `HardeningTests` |

After pulling this version, run `python manage.py migrate` to add the new database constraints. The migration first
removes duplicate GPS readings that older versions could have saved.

---

## Deployment (Vercel + Supabase)

The live site is **https://vigil-pacana-johnmark-g2.vercel.app**. It is deployed from the `main` branch: every merge into `main` deploys
automatically.

| Requirement | How it is met |
|---|---|
| Hosting | Vercel (Hobby plan), function region `hnd1` (Tokyo), next to the Supabase database (`ap-northeast-1`) |
| Database | Supabase PostgreSQL (session pooler). SQLite is only used by the test runner |
| `DEBUG = False` | `DEBUG` is not set on Vercel, and `config/settings.py` defaults it to `False` |
| Secrets | `SECRET_KEY` and `DATABASE_URL` are Vercel environment variables, never in the code |
| `ALLOWED_HOSTS` / `CSRF_TRUSTED_ORIGINS` | Added automatically from Vercel's `VERCEL_PROJECT_PRODUCTION_URL` / `VERCEL_URL` (`config/settings.py`) |
| HTTPS | Vercel serves HTTPS; Django trusts `X-Forwarded-Proto`, redirects http to https and sends HSTS |
| Static files | Vercel runs `collectstatic` during the build (because `STATIC_ROOT` is set) and serves `/static/` from its CDN. WhiteNoise serves them when running elsewhere with `DEBUG=False` |
| Production server | Vercel's Python runtime runs the WSGI app (`config.wsgi.application`); `runserver` is never used. It replaces gunicorn, which serverless hosting doesn't use |
| Uploads | Vercel's filesystem is read-only, so profile photos are stored in the database (`accounts/storage.py`) |
| Migrations | Run against Supabase from a computer with the production `DATABASE_URL` (step 4 below) |
| Custom 404 | `templates/404.html` is shown because `DEBUG` is `False` |

### Deployment steps I followed

1. **Production settings** (branch `deploy/production-settings`): Vercel domains in `ALLOWED_HOSTS` and
   `CSRF_TRUSTED_ORIGINS`, `SECURE_PROXY_SSL_HEADER`, HTTPS redirect + HSTS on Vercel, database connections
   closed after each request, WhiteNoise, console logging. Added `vercel.json` (region `hnd1`) and
   `.python-version` (3.13).
2. **Uploads** (branch `fix/profile-photo-storage`): profile photos moved to a database storage backend.
3. **Database:** ran the migrations and the sample data against Supabase from my computer, using the
   production `DATABASE_URL` in `.env`:
   ```bash
   python manage.py migrate
   python manage.py seed_demo      # sample trips for rider_test and sample_rider
   ```
   The two test accounts already existed in Supabase from Project Development 2 (same passwords as above).
4. **Vercel project:** Vercel dashboard → **Add New… → Project** → import
   `WiddyWattz/Vigil-Pacana-JohnMark-G2`. Vercel detects Django from `manage.py` (framework preset
   **Django**, no build command needed). Production branch: `main`. Project name `vigil-pacana-johnmark-g2`.
5. **Environment variables** (Project → Settings → Environment Variables, for Production and Preview):

   | Name | Value |
   |---|---|
   | `SECRET_KEY` | a new random key, different from the one on my computer |
   | `DATABASE_URL` | the Supabase **Session pooler** URI (port 5432) |
   | `DB_SSL_REQUIRE` | `True` |

   `DEBUG` is left unset (so it is `False`). `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` don't need to be set.
6. **Deploy:** merging `develop` into `main` triggers the production deployment. Then I checked the live
   site in a private window: login for both roles, start/track/end a Demo trip, trip history, profile,
   the 403 page for the wrong role and the custom 404 page.

Free hosting note: Supabase pauses a free project after about a week without use. If the site shows a
server error, resume the project in the Supabase dashboard and wait a few minutes.

---

## Project structure

```
vigil/
├── config/                 # Django project settings & root URLs
│   ├── settings.py         # reads SECRET_KEY / DATABASE_URL from .env
│   └── urls.py
├── accounts/               # users, roles, registration, login/logout, profile
│   ├── models.py           # custom User (role, contact_number, profile_photo, speed_limit) + LoginActivity
│   ├── forms.py            # server-side validation
│   ├── views.py
│   ├── decorators.py       # @role_required
│   ├── storage.py          # stores uploaded profile photos in the database (StoredFile)
│   ├── signals.py          # records each login for the dashboard charts
│   └── tests.py
├── dashboards/             # role-specific dashboards + admin user management
│   ├── views.py
│   └── tests.py
├── trips/                  # core feature: trip tracking & history
│   ├── models.py           # Trip, SpeedReading, SpeedAlert
│   ├── forms.py            # StartTripForm, ReadingForm (JSON validation), TripEditForm
│   ├── views.py            # start / track / readings API / end, list / detail / edit / delete
│   ├── management/commands/seed_demo.py   # sample trips for the deployed demo
│   └── tests.py
├── templates/
│   ├── base.html, base_dashboard.html, 400.html, 403.html, 403_csrf.html, 404.html, 500.html
│   ├── accounts/           # login, register, profile, change_password
│   ├── dashboards/         # user_dashboard, admin_dashboard, manage_users
│   ├── trips/              # start_trip, track_trip, trip_list, trip_detail, trip_edit, trip_confirm_delete
│   └── partials/           # icons, messages, form field, avatar, chart, ring
├── static/
│   ├── css/                # common.css, auth.css, dashboard.css, trips.css
│   ├── js/main.js          # toasts, mobile menu, photo preview
│   ├── js/trip-tracker.js  # GPS / demo ride, live speedometer, alerts, sends readings to Django
│   └── img/
├── docs/                   # PD2 and PD3 reports and the Final SRS (PDF)
├── vercel.json             # Vercel settings: function region hnd1 (Tokyo)
├── .python-version         # Python 3.13 for the Vercel build
├── requirements.txt
└── manage.py
```

---

## Setup

### 1. Clone and install

```bash
git clone https://github.com/WiddyWattz/Vigil-Pacana-JohnMark-G2.git
cd Vigil-Pacana-JohnMark-G2
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Create the Supabase database

1. Create a project at [supabase.com](https://supabase.com) and set a database password.
2. Click **Connect** → **Connection string** → **URI**, and choose **Session pooler**
   (the "Direct connection" host only works on IPv6 networks).
3. Copy the string and replace `[YOUR-PASSWORD]` with your database password. If the password has
   special characters (`? @ : / # + ,` …), URL-encode them, e.g. `?` → `%3F`, `+` → `%2B`, `,` → `%2C`.

### 3. Configure `.env`

Create a file named `.env` in the project root with these variables:

| Variable | Example / meaning |
|---|---|
| `SECRET_KEY` | Long random string. Generate one with `python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"` |
| `DEBUG` | `True` only on your own computer while developing; `False` everywhere else (custom error pages are shown) |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` |
| `DATABASE_URL` | `postgresql://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres` |
| `DB_SSL_REQUIRE` | `True` for Supabase |
| `TEST_ON_POSTGRES` | Optional. `True` runs the tests on `DATABASE_URL` instead of SQLite |

**Never commit `.env`**: it's already in `.gitignore`.

### 4. Create the tables and an administrator

```bash
python manage.py migrate             # creates the account AND trip tables
python manage.py createsuperuser     # this account is automatically an Administrator
python manage.py runserver
```

Open http://127.0.0.1:8000/ — you'll land on the login page.

### 5. Run the tests

```bash
python manage.py test
```

The tests run on a temporary local SQLite database, so they don't need the Supabase connection, finish in
under a minute, and never touch your real data. Run one app or one group of tests with:

```bash
python manage.py test trips                      # trip feature only
python manage.py test trips.tests.HardeningTests  # PD3 hardening tests only
```

To run them against PostgreSQL instead, set `TEST_ON_POSTGRES=True` in `.env` and use
`python manage.py test --keepdb`. Supabase's pooler keeps connections open, which stops Django from
deleting the test database, and `--keepdb` avoids that.

---

## How the key parts work (for the defense)

- **Custom user model** (`accounts/models.py`): extends Django's `AbstractUser`, so we keep
  Django's username, password hashing, and sessions, and only *add* `role`, `contact_number`,
  `profile_photo`, and `speed_limit`. `email` is made `unique=True`.
- **Password hashing**: `set_password()` stores `pbkdf2_sha256$<iterations>$<salt>$<hash>`.
  The real password can't be read back; login uses `check_password()` to compare.
- **Role redirect**: after login Django goes to `LOGIN_REDIRECT_URL` (`dashboards:home`),
  which looks at `request.user.role` and redirects to the admin or rider dashboard.
- **`@role_required(...)`** (`accounts/decorators.py`): wraps `@login_required` (guests → login page)
  and raises `PermissionDenied` (→ `403.html`) if the role doesn't match.
- **Profile security**: the profile URL has no user ID; the form always edits `request.user`, so
  nobody can open someone else's profile. `role` is not in the profile form, so users can't promote themselves.
- **Dashboard data is real**: counts come from the database, the weekly chart counts rows in
  `LoginActivity` (saved by the `user_logged_in` signal) and new registrations per day.

---

## Git workflow

| Branch | Purpose |
|---|---|
| `main` | Stable releases only. Changes arrive only by Pull Request from `develop` |
| `develop` | Integration branch, created from `main` |
| `feature/trip-tracking` | Trip models, Start Trip, live GPS tracking, speed alerts, End Trip |
| `feature/trip-history` | Trip list, detail, edit, delete, dashboard integration, docs |
| `fix/iss-04-test-database` | PD3: tests on local SQLite (ISS-04) |
| `fix/iss-01-03-gps-tracking` | PD3: HTTPS check, wake lock, GPS accuracy filter (ISS-01 to ISS-03) |
| `hardening/validation-error-handling` | PD3: error pages, JSON validation, GET/POST-only views, role checks |
| `hardening/data-integrity` | PD3: database constraints, row locking, atomic saves, duplicate readings |
| `test/core-feature-tests` | PD3: hardening tests for the trip feature |
| `docs/pd3-hardening-report` | PD3: README and hardening report |
| `deploy/production-settings` | Final: Vercel settings, `vercel.json`, HTTPS, WhiteNoise, logging |
| `fix/profile-photo-storage` | Final: profile photos stored in the database (read-only filesystem on Vercel) |
| `deploy/sample-data` | Final: `seed_demo` command for sample trips |
| `deploy/readme-and-srs` | Final: README deployment section and Final SRS |

Flow: `feature/*`, `fix/*`, `hardening/*`, `test/*`, `deploy/*` → Pull Request into `develop` → Pull Request from `develop` into `main`.
Merged branches are kept.
