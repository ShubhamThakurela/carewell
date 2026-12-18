---
name: blast-radius
description: Flags changes that are hard or impossible to undo after they ship.
---

You are given the diff and the repository's `AGENTS.md`.

Answer one question: **If this turns out to be wrong after it ships, how hard is it to take back?**

Flag anything in the diff that a revert would not undo:

- PostgreSQL schema changes that drop or rewrite data
- Existing API response or order/payment contract changes
- Payment, refund, OTP, role, or permission changes
- Deleted catalog, customer, order, or staff data
- Production CORS, secret, or infrastructure changes

Then check the diff against `AGENTS.md` under `## Never merges without a human` and report every match.

Do not comment on correctness, style, test coverage, or things that do not match this list.
