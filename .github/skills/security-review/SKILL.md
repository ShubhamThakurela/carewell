---
name: security-review
description: The security rules specific to this pharmacy app - authentication, payments, secrets, and untrusted input. Use when touching backend auth, payments, database settings, or API input.
---

# Security review

## Trust boundaries

- `backend/app/auth.py` handles OTP verification, bearer sessions, roles, and mobile-number normalization.
- `backend/app/payments.py` verifies Razorpay signatures and creates/refunds payment links.
- `backend/app/database.py` reads database credentials and validates `PHARMACY_DB_SCHEMA`.
- `backend/app/main.py` applies CORS and exposes HTTP routes.
- `carewell/*Api.ts` crosses the network boundary and must preserve bearer auth and API contract shapes.

## Never

- Commit `backend/.env` values or provider credentials.
- Return debug OTP values outside `APP_ENV=development` or `PHARMACY_OTP_MODE=local`.
- Accept payment or refund state changes without Razorpay signature verification.
- Store card numbers, CVVs, bank credentials, or payment tokens.
- Fabricate catalog, stock, batch, MFG, expiry, or final pricing data.

## Before merging security-sensitive changes

- Run `cd backend && pytest`.
- Verify production mode rejects local OTP and missing payment credentials.
- Verify Razorpay webhook and refund tests cover signature failures.
- Check CORS origins and bearer-auth behavior remain explicit.
