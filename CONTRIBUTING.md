# Contributing

Thanks for your interest in contributing to Spotter Weather-Aware Truck Routing.

## Development Setup

Follow the verified local setup steps in [README.md#getting-started](README.md#getting-started) to configure Python 3.12+, Node.js 20+, and the required `.env` files.

## Running Tests

Run both test suites before opening a pull request:

```bash
# Backend (from backend/)
pytest -q

# Frontend (from frontend/)
npm run test
npm run build
```

## Commit Style

This repository uses [Conventional Commits](https://www.conventionalcommits.org/), matching the existing history (`feat:`, `fix:`, `perf:`, `test:`, `docs:`, `chore:`). Keep commit subjects concise and imperative.

## Project Rules

- **Tests first for business logic:** Write unit tests before implementing or changing logic in `backend/trucking/services/`.
- **Pure functions in services:** Keep business logic in pure, framework-independent functions under `backend/trucking/services/`; keep API views under `backend/trucking/api/` thin.
- **No secrets in git:** Never commit API tokens, `.env` files, or credentials. Use environment variables and keep `.env.example` files updated when adding configuration.
- **Green CI:** All backend (`pytest -q`) and frontend (`npm test`, `npm run build`) checks in [`.github/workflows/ci.yml`](.github/workflows/ci.yml) must pass before merging.
