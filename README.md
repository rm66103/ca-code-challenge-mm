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

### Signing keys

Generate the RSA key pair that signs access tokens and append it to `.env`. Nothing is written to disk except `.env`, which is gitignored:

```bash
PRIV=$(openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048)
PUB=$(printf '%s\n' "$PRIV" | openssl pkey -pubout)
printf 'AUTH_PRIVATE_KEY="%s"\nAUTH_PUBLIC_KEY="%s"\n' "$PRIV" "$PUB" >> .env
```

Delete the empty `AUTH_PRIVATE_KEY=` and `AUTH_PUBLIC_KEY=` lines that came from `.env.example`. This is a development key. Never reuse it anywhere else.

Only the auth service gets the private key. The main app gets only the public key, as `CA_AUTH_PUBLIC_KEY`, and uses it to verify tokens without calling the auth service.

### Start

```bash
docker compose up --build
docker compose exec main_app python manage.py migrate
docker compose exec auth_service python manage.py migrate
```

The main app's database holds brands, reviews, and industries. It has no user, permission, or session tables.

The main app listens on <http://127.0.0.1:8000>. The auth service listens on <http://127.0.0.1:8001>.

On the host, `manage.py` uses the virtualenv above and needs `SECRET_KEY` set in the environment. Inside a container, use the container's Python.

### Styles

The stylesheet is written in Sass under `scss/` and compiled to `main_app/static/css/main.css`. The source is committed; the compiled CSS is not.

`docker compose up --build` compiles it: the main app's image has a Node stage that runs Dart Sass, which is why the main app builds from the repo root (so it can read `scss/`). The main app's Django static pipeline then serves the result, and `docker compose exec main_app python manage.py collectstatic` gathers it for a production server.

To work on the styles locally, install the toolchain once and watch:

```bash
npm install
npm run watch:css
```

`npm run build:css` compiles once. The pages are served with `DEBUG=1` in development, where Django serves static files directly.

### Brand list (React)

The `/brand/` page is a React `<BrandList />` in `frontend/`. It lists every brand, filters by industry, sorts, and paginates, all against the brand list API. It shares the one `scss/` tree, so it looks like the server-rendered pages.

`docker compose up --build` builds it: the main app's image has a Node stage that runs `npm run build`, and the final image copies the bundle to `main_app/static/brand/brand-list.js`, which the Django page loads. The source is committed; the built bundle is not.

To work on it locally, run the dev server, which proxies `/api` to Django on port 8000 and loads the shared SCSS:

```bash
cd frontend
npm install
npm run dev
```

`npm test` runs the component tests once (Vitest and React Testing Library).

## Import WordPress data

With both databases migrated, run the whole import:

```bash
scripts/import.sh
```

It needs Docker and a POSIX shell. On Windows, run it from Git Bash or WSL. It runs these four commands in order, and each one can also be run by itself:

```bash
docker compose --profile import run --rm wp_export
docker compose --profile import down wp_source
docker compose run --rm auth_service python manage.py import_wordpress_users
docker compose run --rm main_app python manage.py import_wordpress_content
```

The export loads `db/dump.sql` into a throwaway MariaDB that has no host port. It writes `users.json` and `content.json` to the `wp_export` volume. No password hashes are exported. The second command removes the MariaDB. To run only the user import or only the content import, run the export and the second command first.

Every imported row keeps its WordPress id. Running the import again creates nothing, and it never changes a row that already exists, including a brand's short description that an editor has set.

The user import creates the 9 WordPress users. The WordPress administrator (id 1, `admin`) becomes a brand editor, and the 8 subscribers become review writers. It prints `created N, skipped M`. If any user row is invalid, for example because it has an unknown WordPress role, the user import stops and writes nothing.

The content import creates the 5 industries, 5 brands, and 60 reviews. Brand and review bodies become plain text, with a blank line between paragraphs. It prints one line per type:

```text
industries: created 5, skipped 0, invalid 0
brands: created 5, skipped 0, invalid 0
reviews: created 60, skipped 0, invalid 0
```

`skipped` means the id already exists. `invalid` means the row failed validation, for example a rating outside 1 to 5. The content import writes an invalid row's reason to stderr, skips the row, and keeps going. Reviews of a skipped brand are skipped too.

Imported users cannot log in until they have a password. To set one:

```bash
docker compose exec auth_service python manage.py changepassword sarah_k
```

## Pages

After the import, the main app serves these pages at WordPress's URLs:

| URL | Page |
| --- | --- |
| `/` | Homepage: a hero and the 6 newest reviews |
| `/brand/` | The React brand list: every brand, filterable by industry, sortable, paginated |
| `/brand/<slug>/` | A brand, its average rating, and all its reviews, newest first |
| `/review/<slug>/` | One review |
| `/review/` and `/review/page/<n>/` | Every review, newest first, 10 per page |
| `/about/`, `/contact/` | Static pages copied from WordPress |

The brand's average rating and review count are computed from its reviews. They are never stored. The pages are styled by the compiled Sass (see Styles above). The `/brand/` list is a React component (see Brand list below).

## API

The brand list and the industry list are public. No token is needed.

| Route | Returns |
| --- | --- |
| `GET /api/v1/brands/` | Brand cards, paginated |
| `GET /api/brands/` | The same list. `/api/v1/` is the versioned route. This URL is the one the spec names. |
| `GET /api/v1/industries/` | Every industry as `{ "slug", "name" }`, not paginated |

Query parameters for the brand list:

- `?industry=insurance` filters by industry slug. Repeat it to match any of several: `?industry=insurance&industry=finance`.
- `?ordering=` takes `-average_rating` (the default), `average_rating`, `-review_count`, or `review_count`. Ties fall back to review count or average, then brand id, so pages never repeat or skip a brand. Brands with no reviews sort last. An unknown value uses the default.
- `?page=` picks the page. `?page_size=` sets its size: 20 by default, 100 at most.

```bash
curl -s 'http://127.0.0.1:8000/api/v1/brands/?industry=insurance&ordering=-review_count&page_size=5'
```

The response has `count`, `next`, `previous`, and `results`. Each card has:

| Field | Value |
| --- | --- |
| `name`, `slug` | strings |
| `industry` | a list of `{ "slug", "name" }` |
| `average_rating` | a number with two decimal places, computed from the reviews, or `null` with no reviews |
| `review_count` | an integer, `0` with no reviews |
| `short_description` | the editor's text, or the first 22 words of the brand body when it is blank |
| `top_review` | `{ "snippet", "rating", "reviewer_name", "slug" }`, or `null` with no reviews |

The top review is the brand's highest-rated review. A tie goes to the newest review, by the date it was written, then to the highest review id. Its `snippet` is the first 24 words of the review.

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

**When the auth service is down.** The main app verifies tokens with its public key and never calls the auth service on a request. Public pages, the brand list, brand detail, and a `PATCH` with a still-valid access token all keep working while the auth service is down. Only getting a token, refreshing one, and logging out fail, since those are the auth service's own endpoints. Once an access token expires an editor cannot get a new one until the auth service is back. No request path crosses services, so nothing fails open.

## Edit a brand's short description

`GET /api/v1/brands/<slug>/` returns one brand card and needs no token. A brand editor can change the brand's `short_description` with `PATCH` and an access token:

```bash
curl -s -X PATCH http://127.0.0.1:8000/api/v1/brands/primepath-bank/ \
  -H 'Authorization: Bearer <access>' \
  -H 'Content-Type: application/json' \
  -d '{"short_description": "Online banking with no monthly fees."}'
```

`/api/brands/<slug>/` serves the same view. Only `short_description` can change. Other fields in the body are ignored.

| Response | When |
| --- | --- |
| `200` | The token has the brand-editor role. The body is the updated brand card. |
| `400` | The text is longer than 300 characters. |
| `401` | No token, or the token is expired, malformed, or not signed by the auth service. |
| `403` | The token is valid but has no brand-editor role, for example a review writer's. |
| `405` | A brand editor sends any method other than `GET` or `PATCH`. The token and role are checked first, so anyone else gets `401` or `403`. |

Send `""` to clear the text. The card then shows the first 22 words of the brand body again. Running the import again does not overwrite an edit.

Run the auth service tests:

```bash
docker compose run --rm auth_service python manage.py test accounts
```

Run the main app tests:

```bash
docker compose run --rm main_app python manage.py test brands
```

## Shared library

Token verification and the role check live in [`ca-auth`](https://github.com/rm66103/ca-auth-lib-mm), a separate repository. Each service installs it from a git tag in its `requirements.txt`:

```text
ca-auth @ git+https://github.com/rm66103/ca-auth-lib-mm.git@v0.1.0
```

The two services can sit on different tags. To move one to a new version, change that line and rebuild that service only. A breaking token change ships as a short compatibility window; the library's own README describes it.

The library's tests run with neither Django service present. They generate RSA keys and sign real tokens, so signature verification is exercised, not mocked:

```bash
git clone https://github.com/rm66103/ca-auth-lib-mm.git
cd ca-auth-lib-mm
pyenv virtualenv 3.15.2 ca-auth-lib
PYENV_VERSION=ca-auth-lib python -m pip install -e .
DJANGO_SETTINGS_MODULE=tests.settings PYENV_VERSION=ca-auth-lib python -m django test tests
```

## Modeling

The data model for both Django services.

Properties marked *(open)* wait on a decision. Everything else is decided.

### Auth service

Owns accounts, passwords, and roles. Nothing else stores them.

#### User

The custom user model. `AUTH_USER_MODEL` is set before the first migration.

- `id` - integer - The WordPress `wp_users.ID`. `1` through `9` in the dump, `admin` is `1`. Reviews store it as `auth_user_id`. New accounts continue past `9`.
- `username` - string - The login, from WordPress `user_login`.
- `password` - hash - Not the WordPress hash. Import forces a reset on the auth service. Django is not taught the WordPress 6.8 hasher (bcrypt over HMAC-SHA384).
- `role` - role - `brand-editor` or `review-writer`. The old names `reader` and `editor` are retired. The token carries this name. User id 1 (`administrator`) is `brand-editor`. User ids 2 through 9 (`subscriber`, the review authors) are `review-writer`.

### Main app

Brands, reviews, and industries. No passwords, no roles, no user rows.

#### Industry

- `id` - integer - WordPress `wp_terms.term_id`. The upsert key for a re-run.
- `name` - string - "Insurance", "Telecom", and so on.
- `slug` - slug, unique - From WordPress `term.slug`.

`GET /api/v1/industries/` lists every row as `{slug, name}` for the filter.

#### Brand

- `id` - integer - WordPress `wp_posts.ID` for `post_type = 'brand'`. The upsert key for a re-run.
- `name` - string - From `post_title`.
- `slug` - slug, unique - From `post_name`, not regenerated. `slugify("Acme Insurance Co.")` would give the wrong slug.
- `industries` - many-to-many to Industry - A brand can be in more than one. The API key is still `industry`, a list.
- `body` - text - Plain text from `post_content`. The import strips `<p>` tags and keeps a blank line between paragraphs. Templates add the markup.
- `short_description` - text, blank until an editor saves one - The blurb the API returns and `PATCH` edits. WordPress has no such field. The import leaves it empty. A read returns the stored text, or the first 22 words of `body` when the column is blank. The same rule is used on the brand cards.
- `website_url` - URL, optional - The brand's site. From postmeta `website_url`. Optional, as in ACF.
- `founded_year` - integer, optional - Whole years only (`1985`, `1978`, `1999`, `2014`, `2005`). Sorts as a number.
- `headquarters` - string, optional - From postmeta `headquarters`.

ACF pointer rows (`_website_url` and the other keys that start with `_` and hold a `field_...` id) are dropped. They point at the plugin's field definition, not a second copy of the value.

No `average_rating` column. See Derived values.

#### Review

- `id` - integer - WordPress `wp_posts.ID` for `post_type = 'review'`. The upsert key for a re-run.
- `brand` - foreign key to Brand - Same database, so a real foreign key.
- `title` - string - From `post_title`.
- `slug` - slug, unique, max length 200 - From `post_name`. One slug is 51 characters, past Django's default of 50.
- `body` - text - Plain text from `post_content`. The import strips `<p>` tags and keeps a blank line between paragraphs. Templates add the markup.
- `rating` - integer, 1 to 5 - Whole stars only. No half stars, now or later. All 60 stored ratings are integers.
- `reviewer_name` - string, optional - The name printed on this review. Not a lookup key.
- `reviewer_location` - string, optional - The city printed on this review.
- `auth_user_id` - integer - The WordPress user id, same value as the auth service's user id. Not a foreign key.
- `created_at` - datetime - From `post_date`.

### Derived values

Computed by `Brand.objects.with_card_stats()`, the brand query the API, the brand page, and the homepage already run. Nothing is stored.

- **Average rating.** The mean of the brand's integer ratings. The mean is a decimal (Acme is about 3.92) and is not stored. A later cached column would be a decimal. Review ratings stay integers. WordPress's stored `average_rating` is wrong for 4 of 5 brands and is not used.
- **Review count.** The number of reviews for the brand.
- **Top review snippet.** The first 24 words of the brand's top review: highest rating, then newest `created_at`, then review id. Returned on the brand query, not stored.

If monitoring shows the endpoint is slow, a background job keeps a stored average with the highest review id it covers. It saves only if no newer review arrived while it was calculating. Edits and deletes always recalculate.

### How the two services connect

- **No cross-database foreign key.** `Review.auth_user_id` is a plain column. The import writes the same id on both sides. The database cannot check it.
- **Look up accounts by id, never by name.** `reviewer_name` matches the WordPress account's `display_name` on all 60 reviews today, and it is still only the byline text. That name is not imported onto the account.
- **Public pages do not call the auth service.** A review's byline is on the review, so pages render when the auth service is down.
- **The id is the WordPress user id.** Both imports write `wp_users.ID`. The token's `sub` claim is that same integer, as a string. No separate legacy-id column. The token also carries expiry, a roles claim (`brand-editor` or `review-writer`), and `schema_version` starting at `1`.
- **`request.user` in the main app is not a row.** Each request builds a small in-memory principal from the token claims. No user table, no password, no role column.

### Why the byline lives on the review

The byline is the credit on a review: the reviewer's name and city, like "Sarah K. — Denver." It is stored on the review as plain text (`reviewer_name` and `reviewer_location`), copied from WordPress as published, and printed on the pages as display text. It is never used to look up an account.

- **Location.** Sarah K. has reviews in Denver, Stamford, and Marble Falls. A city on the account would keep one and drop the others.
- **Name.** The review keeps the name it was published with. A later rename of the account does not rewrite old reviews.
- **Pillar 5.** A `User` or `Reviewer` in the main app would need a password and a role, which the main app cannot store.

### Left out on purpose

- WordPress `display_name`. The printed name is `reviewer_name` on the review. The account does not store a name.
- WordPress `post_author` on brands and pages. It is `0` and points at no user.
- ACF pointer rows such as `_website_url`. The value is `field_brand_website_url`, the plugin's field id, not a second copy of the website.
- WordPress's stored `average_rating`, unless a live task asks to show it next to the derived value.
- Yoast title and meta description. Read all five. They are search-page blurbs, including Acme's frozen "Read 12 independent customer reviews…". Not imported.
- A `ReviewerProfile` for biographical data. The WordPress users have nothing to fill it with yet.

## Source files

These four files were copied from the original challenge repo.

- `db/dump.sql` is the database snapshot the migration reads. The import uses this file instead of a running WordPress database.
- `scripts/seed.sh` is the same content in a form you can read: brands, reviews, users, and industries. It is a WordPress bootstrap script. Do not run it on the host. Use it to check what the dump contains.
- `CHALLENGE.md` is the spec. Check finished work against it.
- `reference/theme.css` is the theme CSS. The SCSS you write is compared with this file. Leave the file as it was copied.
