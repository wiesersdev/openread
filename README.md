<picture>
  <source media="(prefers-color-scheme: dark)" srcset="static/img/logo-light.png">
  <img src="static/img/logo-dark.png" alt="OpenRead icon" width="96">
</picture>

# OpenRead

![GitHub stars](https://img.shields.io/github/stars/jerwieser/openread?style=social)
![GitHub forks](https://img.shields.io/github/forks/jerwieser/openread?style=social)
![GitHub watchers](https://img.shields.io/github/watchers/jerwieser/openread?style=social)
![GitHub repo size](https://img.shields.io/github/repo-size/jerwieser/openread)
![GitHub language count](https://img.shields.io/github/languages/count/jerwieser/openread)
![GitHub top language](https://img.shields.io/github/languages/top/jerwieser/openread)
![GitHub last commit](https://img.shields.io/github/last-commit/jerwieser/openread)

The right books, in the right order. Pick a subject, follow a reading track of books through it one at a time, and talk to readers who have read them. OpenRead is an alternative to Goodreads. No ads, no commercial incentive.

[Live at openread.cloud →](https://www.openread.cloud)

## Features

- **Reading tracks**: a handful of books, in order, that take you into one subject.
- **Your shelf**: what you want to read, are reading, and have finished, and the tracks you keep.
- **Readers**: see who has read a book and ask them about it.
- **Your own tracks**: put books in your own order and share them with a link.

## Built with

Django 6.1, HTML, HTMX, Bootstrap 6, django-allauth, and PostgreSQL. The app is one Django project:

- `config/` settings, split into base, local, production, and test
- one app per part of the site (`accounts`, `catalogue`, `tracks`, `bookshelf`, `reflections`, `messaging`, `suggestions`)
- writes go through service functions, reads through selectors, and views stay thin
- `templates/` and `static/` are the pages

The previous React client is in `archive/frontend`. It is kept for reference and is not built or served.

Pictures go to disk locally and to Azure Blob Storage in production. Mail is printed in the logs locally and sent with Azure Communication Services in production.

## Getting started

You need [Docker](https://docs.docker.com/get-docker/) and `make`.

`make up` migrates on startup. If Postgres already has the previous OpenRead tables, that migration keeps them: the catalogue, shelves, tracks, reflections, messages and suggestions. Reader accounts stay too, because those rows point at them, and an existing password still signs in.

```bash
make up
```

On a brand-new database there is nothing to read until you seed it or sign up and suggest books:

```bash
make seed
```

The site is at http://localhost:8000. Emails aren't sent locally: they're printed in the logs (`make logs`), confirmation link included.

Run `make help` for the other commands. `make test` runs the tests, which also need [uv](https://docs.astral.sh/uv/) and a local Postgres (the one `make up` publishes on port 5432).

## Contributing

Issues and pull requests are welcome. Please follow the [code of conduct](CODE_OF_CONDUCT.md), and report security problems as described in [SECURITY.md](docs/SECURITY.md).

## License

The code is under the GNU AGPL v3.0, and the catalogue of books and tracks under CC BY-SA 4.0.
