---
name: shipping-a-change
description: What to update when you change something in this repo, and what done requires. Use before opening a pull request.
---

# Shipping a change

## Adding a FastAPI route

1. Implement domain behavior in `backend/app/<domain>.py`.
2. Register the route in `backend/app/main.py`.
3. Add or update `backend/tests/test_<domain>.py`.
4. Run `cd backend && pytest`.

## When you change this, also change that

| Change | Also update |
|---|---|
| `backend/app/main.py` route registration | Matching module, tests, and README API examples |
| `backend/app/database.py` | Startup migration SQL, matching tests, and `backend/README.md` |
| `backend/app/orders.py` | `carewell/ordersApi.ts`, `carewell/checkoutApi.ts`, and order tests |
| `backend/app/payments.py` | Payment tests and payment setup documentation |
| `backend/app/auth.py` | `carewell/authApi.ts`, account session hook, and auth tests |
| `carewell/*Api.ts` | Matching hooks and UI consumers; run `npx tsc --noEmit` |

## Done

- Run `cd backend && pytest`.
- Run `cd carewell && npx tsc --noEmit`.
- Add a regression test for every behavior change.
