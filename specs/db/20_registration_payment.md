# DB-20 / BE-15 Registration with or without payment

Why: the owner asked (2026-11-30) that member registration work both with
payment and without payment, and that admins control this for every kind of
member.

Scope: db/migrations/0025_registration_payment.sql;
db/tests/16_registration_payment/t01_payment_required.sql;
api/app/api/admin_categories.py, api/app/api/membership_public.py,
api/app/public.py, api/app/services/application_service.py,
api/app/services/approval_service.py, api/app/services/assistant_service.py,
api/app/schemas/applications.py, api/app/api/admin_applications.py;
web/src/app/admin/content/types-tab.tsx, web/src/app/admin/dashboard.tsx;
api/tests/test_registration_payment.py. No new package.

Contract
1. membership_categories gets `payment_required boolean NOT NULL DEFAULT
   true` (every existing type keeps asking for payment). The fee amount is
   kept when payment is switched off, so switching it back on restores it.
2. A new application in a type with payment_required = false gets
   fee_poisha 0 (trigger dcab.membership_applications_fill_fee and the API
   both use the effective fee). Fee 0 already means: no invoice, submit goes
   straight to under_review, approval needs no payment.
3. On submit, if the type no longer requires payment and the application has
   no paid invoice, its fee becomes 0 and any open invoice is cancelled
   ("payment not required"), so a draft started earlier follows the switch.
4. Admin, Content -> Membership types: a "Payment needed to register" box
   on each type (PATCH payment_required; audited as
   membership.category_updated). The list shows "Free registration" for a
   type without payment.
5. Public type lists (/v1/membership/categories, /v1/public/categories) and
   the assistant show fee 0 / "Free registration" for such a type.
6. Admin "Approve without payment" for one application: POST
   /v1/admin/applications/{id}/approve with {"waive_fee": true} accepts a
   payment_pending or under_review application whose fee is unpaid, cancels
   its open invoice ("fee waived by admin"), sets its fee to 0 and approves
   it in the same transaction; audit application.fee_waived with the old
   fee. A paid fee is never waived. Without waive_fee nothing changes.
   The dashboard lists payment_pending applications too, with that button.
7. Renewals and upgrades are unchanged.

Tests: DB t01 (app) default true; fee 0 for a no-payment type; fee kept for
a paying type. API: no-payment type submits to under_review with no invoice;
approve with waive_fee from payment_pending; plain approve still refuses an
unpaid fee; non-admin refused. Regression: all folders.
