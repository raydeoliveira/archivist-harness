# Security Policy — Archivist Harness

Report security vulnerabilities privately via GitHub Security Advisories for `raydeoliveira/archivist-harness`.

## Privacy & Local-First Boundary

- `archivist-harness` makes zero outbound network calls.
- All GEDCOM, ledger, SQLite FTS5, and crop-spec operations run locally against the caller's vault.
- Never commit personal `vault/`, `*.ged`, or `living_shield_patterns.json` files to public repositories.
