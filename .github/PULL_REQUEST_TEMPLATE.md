## Summary

<!-- Describe what changed and why. -->

## Verification Evidence

Check every gate run locally before opening this PR (this repository intentionally does not use GitHub Actions):

- [ ] `uv lock --check`
- [ ] `uv run --frozen --extra dev pytest -v`
- [ ] `uv run --frozen --extra dev ruff check src tests`
- [ ] `uv run --frozen python -m compileall -q src tests`
- [ ] `uv run --frozen --extra dev pip-audit -r requirements.txt`
- [ ] `docker compose config --quiet` & `docker compose -f docker-compose.dev.yml config --quiet`

## Safety & Hygiene Checklist

- [ ] Added or updated regression tests in `tests/test_v3_contracts.py`
- [ ] Updated relevant docs (`docs/API-REFERENCE.md`, `docs/CLI-REFERENCE.md`, `docs/CAPABILITIES.md`, or `CHANGELOG.md`)
- [ ] Confirmed zero secrets, `.env` values, real email addresses, or local paths in `git diff`
- [ ] Confirmed no `.github/workflows/` files were added
