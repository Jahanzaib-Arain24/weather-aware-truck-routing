---
trigger: always_on
---

- Follow SPOTTER_BUILD_GUIDE.md exactly. Never invent thresholds, features or endpoints.
- Work in small phases. After each phase: run tests, summarise changes, STOP for approval.
- Keep business logic in pure functions under backend/trucking/services. Views stay thin.
- Write unit tests BEFORE implementing risk.py, sampling.py and recommend.py.
- Never put API tokens in code or the frontend. Use env vars and keep .env.example updated.
- Type hints + short docstrings on all Python functions. Small functions, clear names, no dead code.
- Frontend: functional components, hooks, no prop-drilling beyond two levels, no giant files (>250 lines).
- Never fake or hardcode weather/route data to make something "work". If an API fails, surface an error.
- Do not add libraries that are not in the guide without asking.
- Explain unfamiliar code simply when asked; the developer must be able to explain every module in a video.
- Commit-ready code: no console.log leftovers, no commented-out code, no TODO without a note.
