LOCAL = docker compose -f docker/docker-compose.yml

.PHONY: up down logs shell psql migrate makemigrations seed covers author-books upload-works complete import-tracks topic-tracks launch-tracks lint test reset-db help

envs/.env.local:
	cp envs/.env.local.example $@

up: envs/.env.local ## Start Postgres and Django (http://localhost:8000)
	$(LOCAL) up --build -d
	@echo "OpenRead: http://localhost:8000"

down: ## Stop the local stack (keeps the database)
	$(LOCAL) down

logs: ## Tail logs. Local emails, including confirmation links, are printed here.
	$(LOCAL) logs -f

shell: ## Django shell inside the web container
	$(LOCAL) exec web python manage.py shell

psql: ## psql into the local database
	$(LOCAL) exec db sh -c 'psql -U $$POSTGRES_USER -d $$POSTGRES_DB'

migrate: ## Apply migrations
	$(LOCAL) exec web python manage.py migrate

makemigrations: ## Create migrations. Usage: make makemigrations args="accounts"
	$(LOCAL) exec web python manage.py makemigrations $(args)

seed: ## Load the small demo catalogue
	$(LOCAL) exec web python manage.py seed_demo

covers: ## Download a cover for each book that does not have one (Open Library, then Wikidata)
	$(LOCAL) exec web python manage.py fetch_covers

author-books: ## List an author's books on Open Library (author="Jane Austen"; save=1 writes data/openlibrary/)
	uv run python -m catalogue.author_books "$(author)" $(if $(save),--save)

upload-works: ## Add saved works to the database (files="data/openlibrary/*.json", dry=1 to preview)
	uv run python manage.py upload_works $(or $(files),data/openlibrary/*.json) $(if $(dry),--dry-run)

complete: ## Fill in languages and editions of works already stored (limit=5 for a short run)
	uv run python manage.py complete $(if $(limit),--limit $(limit))

import-tracks: ## Copy five tracks from openread.cloud, with their covers and books
	uv run python manage.py import_tracks

topic-tracks: ## Add public tracks on dating, politics, mythology, maths, biology and philosophy
	$(LOCAL) exec web python manage.py add_topic_tracks --covers

launch-tracks: ## Add 100+ public launch tracks, including recommendation lists
	$(LOCAL) exec web python manage.py add_launch_tracks --covers

lint: ## Ruff
	uv run ruff check .
	uv run ruff format --check .

test: ## Tests (needs Postgres, and uv)
	uv run pytest

reset-db: ## Wipe the local database and start fresh
	$(LOCAL) down -v
	$(LOCAL) up --build -d

help:
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-16s %s\n", $$1, $$2}'
