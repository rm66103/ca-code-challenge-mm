# ConsumerAffairs reviews

A Django app that replaces a small WordPress reviews site. The API uses Django REST Framework. The main app and the auth service each use their own SQLite file. Token verification and role checks come from the shared library [`ca-auth`](https://github.com/rm66103/ca-auth-lib-mm), installed by tag.

## Setup

Use Python 3.15.2. The virtualenv name is `ca-takehome`.

Install that Python once, then create the virtualenv from the project directory:

```bash
pyenv install 3.15.2
pyenv virtualenv 3.15.2 ca-takehome
```

Turn it on before you install packages or run Python:

```bash
pyenv activate ca-takehome
```

`python --version` should print `Python 3.15.2`.

Turn it off when you are done:

```bash
pyenv deactivate
```

## Run

Copy the environment file:

```bash
cp .env.example .env
```

Set `GITHUB_TOKEN` in `.env` to a fine-grained GitHub token with read-only Contents access on `rm66103/ca-auth-lib-mm`. The auth service build needs it while the library repo is private.

### Signing keys

Generate the RSA key pair that signs access tokens and append it to `.env`. Nothing is written to disk except `.env`, which is gitignored:

```bash
PRIV=$(openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048)
PUB=$(printf '%s\n' "$PRIV" | openssl pkey -pubout)
printf 'AUTH_PRIVATE_KEY="%s"\nAUTH_PUBLIC_KEY="%s"\n' "$PRIV" "$PUB" >> .env
```

Delete the empty `AUTH_PRIVATE_KEY=` and `AUTH_PUBLIC_KEY=` lines that came from `.env.example`. This is a development key. Never reuse it anywhere else.

### Start

```bash
docker compose up --build
docker compose exec main_app python manage.py migrate
docker compose exec auth_service python manage.py migrate
```

The main app's database holds brands, reviews, and industries. It has no user, permission, or session tables.

The main app listens on <http://127.0.0.1:8000>. The auth service listens on <http://127.0.0.1:8001>.

On the host, `manage.py` uses the virtualenv above and needs `SECRET_KEY` set in the environment. Inside a container, use the container's Python.

## Import WordPress users

Export the WordPress data, then import the users:

```bash
docker compose --profile import run --rm wp_export
docker compose --profile import down wp_source
docker compose exec auth_service python manage.py import_wordpress_users
```

The first command loads `db/dump.sql` into a throwaway MariaDB that has no host port. It writes `users.json` to the `wp_export` volume, and no password hashes are exported. The second command removes the MariaDB. The third command creates the 9 WordPress users and keeps their WordPress ids. The WordPress administrator (id 1, `admin`) becomes a brand editor. The 8 subscribers become review writers.

The import prints `created N, skipped M`. A user whose id already exists is skipped and keeps its role and password, so running the import again creates no users. If any row is invalid, for example an unknown WordPress role, the import stops and writes nothing.

Imported users cannot log in until they have a password. To set one:

```bash
docker compose exec auth_service python manage.py changepassword sarah_k
```

## Get a token

Set a password for the brand editor:

```bash
docker compose exec auth_service python manage.py changepassword admin
```

Log in. The response has a five-minute `access` token and a one-day `refresh` token:

```bash
curl -s -X POST http://127.0.0.1:8001/api/v1/token/ \
  -H 'Content-Type: application/json' \
  -d '{"username": "admin", "password": "<password>"}'
```

Get a new access token, then log out to revoke the refresh token:

```bash
curl -s -X POST http://127.0.0.1:8001/api/v1/token/refresh/ \
  -H 'Content-Type: application/json' -d '{"refresh": "<refresh>"}'
curl -s -X POST http://127.0.0.1:8001/api/v1/logout/ \
  -H 'Content-Type: application/json' -d '{"refresh": "<refresh>"}'
```

The access token carries `sub` (the user id, as a string), `roles`, `schema_version`, and `exp`. A refresh re-reads the user's current role, so a demoted editor loses the role within five minutes.

Run the auth service tests:

```bash
docker compose run --rm auth_service python manage.py test accounts
```

Run the main app tests:

```bash
docker compose run --rm main_app python manage.py test brands
```

## Source files

These four files were copied from the original challenge repo.

- `db/dump.sql` is the database snapshot the migration reads. The import uses this file instead of a running WordPress database.
- `scripts/seed.sh` is the same content in a form you can read: brands, reviews, users, and industries. It is a WordPress bootstrap script. Do not run it on the host. Use it to check what the dump contains.
- `CHALLENGE.md` is the spec. Check finished work against it.
- `reference/theme.css` is the theme CSS. The SCSS you write is compared with this file. Leave the file as it was copied.
