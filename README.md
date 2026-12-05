# Vigil

My IM2 project. Vigil is a speed monitor for motorcycle riders. You record a trip in the browser, and if you go over your own speed limit the phone beeps and vibrates. After the ride you can look back at your trips.

**Live site:** https://vigil-pacana-johnmark-g2.vercel.app
**SRS:** [docs/Vigil-Pacana-JohnMark-G2-SRS.pdf](docs/Vigil-Pacana-JohnMark-G2-SRS.pdf)

John Mark P. Pacaña · Section G2

Built with Django, PostgreSQL (Supabase), and hosted on Vercel.

## Test accounts

| Role | Username | Password |
|---|---|---|
| Admin | `admin_test` | `Vigil-0e9e64!` |
| Rider | `rider_test` | `Vigil-29aaaf!` |

These are test passwords only. `rider_test` already has some sample trips. On a laptop, start a trip and pick **Demo (simulated GPS)**, since laptops don't have GPS. On a phone you can use real GPS.

## Features

- Register, login, logout
- Rider and Admin dashboards (each role only sees its own)
- Profile with photo, password change, and your own speed limit
- Admins can manage users (change role, activate/deactivate)
- **Core feature: trip tracking.** Start a trip, see your live speed, get an alert when you're over the limit, then end it. The server works out the distance, time, and average and top speed.
- **Trip history.** List, search, view, rename, add notes, delete.

Riders only see their own trips. Admins can see everyone's but can't edit them.

## Run it locally

```bash
git clone https://github.com/WiddyWattz/Vigil-Pacana-JohnMark-G2.git
cd Vigil-Pacana-JohnMark-G2
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

Make a `.env` file in the project folder:

```
SECRET_KEY=any-long-random-string
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1
DATABASE_URL=postgresql://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres
DB_SSL_REQUIRE=True
```

Get the `DATABASE_URL` from Supabase (Connect → Session pooler). Don't commit `.env`, it's in `.gitignore`.

```bash
python manage.py migrate
python manage.py createsuperuser   # this account becomes an Admin
python manage.py seed_demo         # optional: sample trips for rider_test
python manage.py runserver
```

## Running the tests

```bash
python manage.py test
```

There are 76 tests. They use a temporary SQLite database, so they don't need Supabase and finish in under a minute. To run just the trip tests: `python manage.py test trips`.

## How I deployed it

1. Changed the settings for Vercel (branch `deploy/production-settings`). Vercel's domain gets added to `ALLOWED_HOSTS` automatically, Django knows the site is on HTTPS, and `DEBUG` is off unless you set it. Added `vercel.json` to run it in Tokyo, close to Supabase.
2. Vercel can't save uploaded files, so profile photos are stored in the database now (`fix/profile-photo-storage`).
3. Ran `python manage.py migrate` and `python manage.py seed_demo` against Supabase from my laptop.
4. On Vercel: Add New → Project → imported this repo. It detects Django on its own and runs `collectstatic` during the build. It deploys from `main`.
5. Added these environment variables in Vercel: `SECRET_KEY`, `DATABASE_URL`, `DB_SSL_REQUIRE`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`. I didn't set `DEBUG`, so it stays off.
6. Redeployed, then tested it in a private window: both logins, a demo trip, trip history, the 403 page and the 404 page.

Note: free Supabase pauses after about a week of no use. If the site shows a server error, resume the project in Supabase and wait a few minutes.

## Branches

`main` is the stable version and only gets changes through pull requests from `develop`. Work happens in branches off `develop` (`feature/`, `fix/`, `hardening/`, `test/`, `deploy/`), and each one is merged with a pull request. I kept the merged branches.

## Docs

Reports are in `docs/`: PD2 report, PD3 hardening report, and the final SRS.
