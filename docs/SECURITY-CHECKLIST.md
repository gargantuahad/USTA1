# Security self-check

A walk through the areas of the OWASP Application Security Verification Standard, level 1, done by
the developer on 2026-12-25 against the code. It is **not** an independent review: before real money
flows, have someone who did not write the code repeat it with the official checklist and test the
live site.

| Area | State | Where |
|---|---|---|
| Passwords | ✅ Argon2id; 8 to 128 characters, no odd rules; changing one asks for the current one and ends other sessions | `core/security.py`, `auth.py` |
| | ⚠️ New passwords are not compared with lists of leaked ones | to do |
| Guessing | ✅ 10 wrong tries per account and address, 50 per account, 60 sign-ins per address; answers do not reveal whether an email is registered at sign-in or reset | `api/rate_limit.py` |
| | ⚠️ Registration does say that an email is taken. Normal once emails work: show one answer and explain by email | to do |
| Second factor | ❌ None, also not for admins. Give admins one before real money | to do |
| Sessions | ✅ 15-minute access token in memory only; refresh token in an HttpOnly, Secure, SameSite cookie, stored hashed, replaced on every use; reuse ends the session | `auth.py` |
| Access control | ✅ A test lists every endpoint with who must be refused, and fails for new ones that are not listed | `tests/test_authz_matrix.py` |
| Orders and money | ✅ One transition table under row locks; every step × status × role tested; amounts are whole numbers and the ledger must sum to zero | `application/orders.py`, `ledger.py` |
| Input | ✅ Every field has a type and a limit; database access only through parameters; unknown sort and filter values refused | `schemas/` |
| Output | ✅ React escapes text; pages carry a content policy with a fresh nonce, tested with injected markup; the policy's violations are recorded | `shared/lib/csp.ts`, `e2e/security.spec.ts` |
| Cross-site requests | ✅ Changes need a token in a header, not a cookie. Refresh and logout, which use the cookie, are SameSite=Lax | `auth.py` |
| Redirects | ✅ Only paths on this site | `shared/lib/safe-redirect.ts` |
| Uploads | ✅ Images only, decoded and written anew (location data removed), limits on size, pixels and count | `application/media.py` |
| | ℹ️ Images are public to anyone with their address, also those sent in a conversation. The privacy page says so | |
| Webhooks | ✅ Signature and time checked, each event handled once, wrong amounts never activate an order | `application/payments.py` |
| Secrets | ✅ Only in settings; weak ones stop the start; never logged | `core/config.py` |
| Logs | ✅ No bodies, query strings, passwords or tokens; admin changes are in an audit log | `observability.py`, `audit.py` |
| Transport | ✅ https only, HSTS, encrypted and verified database connection | `main.py`, `db/connection.py` |
| Dependencies | ✅ Fixed versions, `pip-audit` and `npm audit` on every change, Dependabot | `ci.yml` |
| Personal data | ✅ Emails visible only to their owner and admins; erasure on request | `cli.py erase-user` |
| | ⚠️ Kyrgyzstan's personal data law: registration, and storing data in Germany | lawyer |
