# E2E smoke tests

Playwright tests for the four scenarios in `planning/PLAN.md`, Section 13.

```bash
cd test
npm ci
npx playwright install chromium        # once
(cd ../frontend && npm ci && npm run build)   # the backend serves frontend/out
npx playwright test
```

Without `BASE_URL`, Playwright starts the real backend on port 8100 with `LLM_MOCK=true`, the
simulator and a new temporary database, and stops it afterwards. If `backend/static/` exists, the
backend serves that instead of `frontend/out`.

To test an app that is already running (it needs `LLM_MOCK=true` and a fresh database):

```bash
BASE_URL=http://localhost:8000 npx playwright test
```

`docker-compose.test.yml` does this in containers. Its Playwright image version must match
`@playwright/test` in `package.json`.

In containers, results stay in the Playwright container. To fetch them, run this from the project
root before `docker compose ... down`:

```bash
docker compose -f test/docker-compose.test.yml cp playwright:/tests/test-results test/
docker compose -f test/docker-compose.test.yml cp playwright:/tests/playwright-report test/
```

The specs share one server and database, so they run one at a time in file name order. Only
`01-fresh-start` relies on the seeded data. After a failure, `npx playwright show-report` opens the
report with the trace and screenshot.
