# Contributing to LOXORA

Thank you for considering a contribution. LOXORA is a focused, beginner-friendly
tool: discover businesses by city/category, clean and deduplicate the records,
show them, and export them to the user's own Google Sheet. Changes that keep
that focus small and safe are welcome; please keep PRs narrow and explain the
"why" in the description.

## Development setup

```powershell
# Windows
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Linux/macOS
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Ground rules (please read before coding)

- **No Instagram/WhatsApp/outreach/marketing automation.** Removed features
  must not return. LOXORA is business discovery + Sheets export only.
- **No scraping of restricted sources.** Do not add providers that extract
  from sources whose terms forbid external storage/reuse (e.g. Google Maps
  content) unless you have express permission. Providers must be authorized
  and have a documented license, attribution requirement, and rate limits.
- **No secrets in the repo.** Use `.env.example` with placeholders only. Never
  commit `.env` files, service-account JSON, private keys, tokens, personal
  contact details, private datasets, real spreadsheet IDs, logs, or local
  databases with user data. `config/` is git-ignored for exactly this reason.
- **Pluggable providers.** Implement the interface in `providers/base.py`.
  A new provider needs: a `name`, a `discover()` method returning normalized
  records, documented license/attribution/rate limits, and tests.
- **Safe city-run management.** Every run must record: unique run ID, city,
  category, date/time, provider, discovered count, unique count, export
  status. Deletion must be preview-first, confirm, and delete only files
  the run exclusively owns. Never delete shared files blindly; if ownership
  is uncertain, skip and report. Google Sheet rows are preserved by default.
- **Never fabricate data.** Missing rating/reviews/etc. stay blank ("not
  listed"). Only surface rating/review count when a provider legitimately
  supplies them.

## Pull requests

1. Fork, branch from `main`.
2. Keep changes small; one concern per PR.
3. Run the tests you touched plus any that cover nearby code.
4. Update README/START_HERE if you change a user-visible command or flow.
5. Describe how you tested (commands + output), and flag any secrets that
   may need rotation if you found exposed credentials during your work.

## Tests

```powershell
python -m unittest discover -s tests -v
```

Provider, CSV-import, dedup, two-city isolation, and deletion tests must all
pass before a PR is merged. Do not claim tests pass unless they actually ran.

## License

By contributing, you agree your contribution is released under the MIT License
(see `LICENSE`), subject to third-party terms documented in the README
(provider licensing/attribution).
