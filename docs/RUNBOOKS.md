# Runbooks

What to do when something goes wrong. Start at **Admin > Overview**: red tiles need a person.
"Commands" are `python -m app.cli …`, on Vercel `backend/scripts/on-vercel.sh …`
([VERCEL.md](VERCEL.md)).

## The site is down

1. Open `/health`, then `/ready`. No answer from either: the host or the last release. Only
   `/ready` fails: the database.
2. Check the host's status pages (vercel-status.com, neonstatus.com) and the plan's usage: a free
   plan over its limit is paused.
3. If it started with a release, go back to the previous version ("Go back" in
   [VERCEL.md](VERCEL.md)), then look for
   the cause.
4. If it lasts more than 15 minutes, tell users where they already talk to you.

## Payments

**A buyer paid, but the order is still "waiting for payment".** The provider's message has not
arrived or was refused.
1. Admin > Overview > "payment notification failures". Look in the provider's dashboard for the
   payment, by order number.
2. If the provider shows it as paid, have it send the notification again. Never change the order in
   the database: the ledger would no longer match.
3. If the order has been cancelled meanwhile, the late payment is refunded automatically.

**A refund failed.** Admin > Finance shows the reason. Fix the cause with the provider, then
"Retry". Tell the buyer when it is sent; the bank decides when it arrives.

**A payout failed.** The money is already back on the seller's balance and the next run tries
again. If it fails twice, ask the seller to check their payout details.

**"The books do not balance"** (a notification to all admins, or `check-books`). This is the most
serious one.
1. Stop payouts: on Vercel set `ESCROW_HOLD_DAYS` to `365` and release; with a worker process, stop
   the worker.
2. Read the listed problems: they name the account or order and the difference.
3. Compare with the provider's dashboard. Correct the ledger only with a new balancing entry written
   and checked by two people, never by changing or deleting rows.
4. Run `check-books` until it is clean, then switch payouts back on.

## An order is stuck

| Status | What moves it | If it does not move |
|---|---|---|
| Waiting for payment | the payment, or 24 hours | see "Payments" |
| In progress | the seller delivers; after the deadline the buyer may cancel | write to the seller; the buyer can open a dispute |
| Delivered | the buyer accepts, or 3 days pass | check that the job `auto_complete_orders` ran (Overview) |
| Revision | the seller delivers again | as "In progress" |
| Dispute | an admin | see below |

If the jobs on the Overview page are late, open the site once: visits start them. If they stay late,
look at Admin > Errors.

## A dispute

Decide within 3 working days.
1. Admin > Disputes: read the gig, the task, the whole conversation and the files.
2. Ask both sides one question each if something is missing. Give them a day to answer.
3. Decide by what was agreed in the gig and the task, not by who is louder:
   - not delivered, or clearly not what was ordered: full refund;
   - partly usable: partial refund for the missing part;
   - delivered as agreed, the buyer changed their mind: pay the seller.
4. Write the reason in the decision. Both sides see it.

A decision cannot be undone. If two admins disagree, wait a day.

## A report

Admin > Reports. Open the gig or conversation it is about.
- **Fraud, or paying outside the site**: suspend the account first, then look at its other orders.
- **Forbidden service, or someone else's work**: reject or take down the gig with a clear reason.
- **Insults**: a warning the first time, suspension the second.
- **A threat to a person, or anything involving a child**: suspend, keep everything, call the
  police. Do not discuss it with the person reported.

Write what you did in the note. It goes to the audit log, not to the people involved.

## Someone cannot get in

- Too many wrong passwords: the account opens again after 15 minutes.
- Forgot the password while emails are off: make sure it is really them (ask about their last
  order), run `reset-link <email>` and send the link **only** to the address or phone they
  registered with. It works once, for an hour.
- An account was taken over: suspend it (this ends all sessions), then the step above, then
  reactivate it.

## "Delete my data"

People may ask for a copy of their data or for erasure. Answer within a month, or sooner if the
lawyer says so.
1. Make sure the request comes from the owner of the account (from the registered address, or with
   details only they know).
2. Unfinished orders and unpaid earnings must be settled first. The command refuses otherwise.
3. Run `erase-user <email>`. It removes the name, address, profile, images, favourites and
   notifications, closes the account and takes down the gigs. Orders, their messages, reviews and
   payment records stay, under "Deleted user": the other side and the law need them.
4. Names or phone numbers inside old messages stay too. Remove them by hand if the person asks.
5. Old backups still hold the data until they are deleted.

## A leaked secret

1. Replace it: `SECRET_KEY` (everyone must sign in again), `PAYMENT_WEBHOOK_SECRET` (change it at
   the provider too), `CRON_SECRET`, the database password (Neon > Reset password), the Blob token.
2. Release. Then look through the logs and the audit log for the time it was exposed.
3. If personal data may have been read, ask the lawyer whether users and the regulator must be told.

## Pilot numbers

Admin > Overview counts accounts, gigs, orders and money. That is enough for a pilot: the site sets
no tracking cookies and uses no analytics service, and the privacy page says so. Vercel's Usage page
shows the number of visits.
