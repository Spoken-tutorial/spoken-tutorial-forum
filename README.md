# Spoken Tutorial Forums

Django 5.2 LTS, Python 3.12 or newer, MariaDB, memcached.

## Getting started

1. Create a new database and import `data/forums_empty.sql`. The accounts, FOSS categories and tutorials are read from the
   database of the main site (spoken-website), so you need a copy of that one, too.
2. Copy `.env.example` to `.env` and fill in the values.
3. Install the programs (on Rocky Linux: `python3.14 python3.14-devel gcc MariaDB-devel pcre2-devel ffmpeg`) and the libraries:

        python3 -m venv env
        env/bin/pip install -r requirements.txt

4. Start it: `env/bin/python manage.py runserver`

To override any settings, create `forums/local_settings.py` and add the settings there.

## Database changes

The app `website` has migrations. On a database that existed before (it already has the tables) run once:

    python manage.py migrate --fake-initial

The tables of the main site (`spoken_auth/models.py`) are never changed by a migration. The forums write only accounts there:
the time of the last login, and a new account at the first login from Spoken Social.

## On the server

- `deploy/release.sh` copies the static files and joins css and js files. Run it after every change in `static/`.
- `deploy/uwsgi.ini`, `deploy/forums-web.socket`, `deploy/forums-web.service`: the application server.
  `systemctl restart forums-web` loads new code; requests wait during the restart.
- `deploy/forums.cron` (as `/etc/cron.d/forums`): removes expired sessions every night.
- Messages: `journalctl -u forums-web`

## Tests

    DJANGO_SETTINGS_MODULE=forums.settings_test python -m unittest forums.tests
