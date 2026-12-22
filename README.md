# GameVault

Local-first personal game library and completion tracker inspired by Daniela's own multi-platform gaming workflow. Original responsive interface, no proprietary game art or imported personal data.

```mermaid
flowchart LR
  A[Browser UI] --> B[Loopback JSON API]
  B --> C[Validation and version checks]
  C --> D[(SQLite)]
```

## Run

Python 3.10+; no dependencies.

```bash
python vault.py
```

Open http://127.0.0.1:8765. Add, edit, remove and filter titles across platforms. Track backlog, playing, paused and completed status, and hours played. Records persist in `gamevault.sqlite3`. Optional `--db path` and `--port 8765`.

The API uses parameterized SQL, a unique title-platform constraint and optimistic versions to detect stale edits/deletes. The UI uses text nodes for user data. The server binds to loopback, restricts Host and cross-origin mutations, and serves an explicit static file allowlist.

```bash
python -m unittest discover -s tests -v
node --check web/app.js
```

Database tests and actual loopback HTTP integration tests exercise validation, persistence, conflicts, deletion and origin restrictions. Browser interaction and manual accessibility review are pending.

## Scope

This is a single-user local prototype, never expose it to the public internet. It has no account system, authentication, cloud sync, external game metadata, console integration or Steam credentials. No usage metrics or personal library entries are published.
