# 0007: SQLite persistence and local file storage

Date: 2026-11-27 · Status: accepted

## Context
A run spans time: extraction runs in the background, the user reviews later, and exports happen on demand. Edits must be kept to grow the eval set.

## Decision
SQLite stores runs, documents, field definitions, extracted values (value, status, page, source text, original model value, flags), edits, and field selections. Uploaded PDFs and exports live in a local, git-ignored data directory. Deleting a run removes its rows and files. Postgres is deferred to v2.

## Consequences
- No database server to run; adequate for single-user v1.
- Results survive refreshes and restarts; exports never re-call the model.
