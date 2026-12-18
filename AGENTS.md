# Carewell repository

## Commands

- Start both apps: `.\run-project.ps1`
- Start backend only: `.\run-project.ps1 -BackendOnly`
- Start mobile/web client only: `.\run-project.ps1 -MobileOnly`
- Start backend manually: `cd backend && .\.venv\Scripts\Activate.ps1 && python -m uvicorn app.main:app --reload`
- Start Expo manually: `cd carewell && npm start`
- Run backend tests: `cd backend && .\.venv\Scripts\Activate.ps1 && pytest`
- Run frontend type check: `cd carewell && npx tsc --noEmit`
- Import reference catalog: `cd backend && python -m app.medicine_import "..\Processed Schema\Carewell_medicine_db.xlsx" "..\Processed Schema\medicines_part2.csv"`

## Conventions

- Backend changes belong under `backend/app/`; keep database setup in `backend/app/database.py`.
- Register FastAPI routes in `backend/app/main.py`, then implement domain behavior in the matching module.
- Frontend API calls belong in `carewell/*Api.ts`; UI state belongs in `carewell/hooks/` or route/page components.
- Keep reference catalog and stock values explicitly labeled as unconfirmed; never fabricate medicine, batch, MFG, expiry, or final pricing data.
- Use `APP_ENV=test` and a dedicated `PHARMACY_DB_SCHEMA` for integration tests.
- Keep real database credentials, OTP secrets, and payment credentials in `backend/.env`, not tracked files.
- Local OTP is test-only: `PHARMACY_OTP_MODE=local` must stay refused outside development.

## Maintenance matrix

| Change | Also update |
|---|---|
| `backend/app/main.py` route registration | Matching module under `backend/app/`, `backend/tests/test_*.py`, `README.md` API examples |
| `backend/app/database.py` schema or table shape | Idempotent startup SQL in `backend/app/database.py`, matching tests, `backend/README.md` |
| `backend/app/orders.py` order or fulfillment flow | `carewell/ordersApi.ts`, `carewell/checkoutApi.ts`, `backend/tests/test_orders.py`, `README.md` |
| `backend/app/payments.py` payment or refund behavior | `backend/tests/test_orders.py`, `backend/README.md`, `README.md` payment setup |
| `backend/app/auth.py` or OTP behavior | `carewell/authApi.ts`, `carewell/hooks/useAccountSession.ts`, `backend/tests/test_auth.py` |
| `carewell/*Api.ts` request or response shape | Matching `carewell/hooks/`, UI consumers, `npx tsc --noEmit` |
| `carewell/app.json` native permissions or plugins | `README.md` setup notes and platform-specific app config |

## Done means

- Run `cd backend && pytest` from the backend environment.
- Run `cd carewell && npx tsc --noEmit`.
- Verify behavior in the affected FastAPI lane and, for UI/API contract changes, verify the Expo client against a running backend.
- Keep existing tests passing and add a regression test that fails when the change is absent.

## Never merges without a human

A person has to have **read this diff** before it lands. Telling an agent "merge it when you're done" is
approving a goal, not this change - so it does not count for anything on this list. Everywhere else it counts
fine, which is the point of having a list.

- Anything under `backend/app/payments.py`, webhook verification, or refund handling
- Anything under `backend/app/auth.py`, OTP verification, role checks, or bearer sessions
- Anything that changes order pricing, availability confirmation, or payment eligibility
- Anything that changes PostgreSQL table shape or deletes or rewrites stored data
- Anything that sends a real customer message or changes CORS, pharmacy permissions, or secret handling
- Anything that changes catalog import semantics or presents reference data as verified inventory

Documentation lives in `README.md`, `backend/README.md`, and `Project_Docs/`.
