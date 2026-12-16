# Frontend Local Development

This frontend can run against the test mock API used by E2E tests.

## Prerequisites

- Node.js 22.23.4+
- npm

## Run UI with Mock API

Option 1: two terminals.

Terminal 1:

npm run mock:api

Terminal 2:

npm run dev:mock

Option 2: one terminal.

npm run dev:mock:with-api

UI URL:

<http://127.0.0.1:3000>

Mock API health URL:

<http://127.0.0.1:8000/health>

## Run E2E Tests

npm run test:e2e

Headed mode:

npm run test:e2e:headed

## Notes

- The mock API is implemented at tests/e2e/support/mock-api-server.mjs.
- E2E uses Playwright webServer config to start required services automatically.
- middleware.ts is production-like and should not contain mock-only logic.
