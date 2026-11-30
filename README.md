# ConsumerAffairs reviews

A Django app that replaces a small WordPress reviews site. The API uses Django REST Framework. Both Django apps use SQLite. A separate auth service and a shared Python package come later. Docker may run those services later. Until then, Python runs on your machine.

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

## Source files

These four files were copied from the original challenge repo.

- `db/dump.sql` is the database snapshot the migration reads. The import uses this file instead of a running WordPress database.
- `scripts/seed.sh` is the same content in a form you can read: brands, reviews, users, and industries. It is a WordPress bootstrap script. Do not run it on the host. Use it to check what the dump contains.
- `CHALLENGE.md` is the spec. Check finished work against it.
- `reference/theme.css` is the theme CSS. The SCSS you write is compared with this file. Leave the file as it was copied.
