# DB-24 Committee position label: Regulatory and Compliance

Why: the owner asked (2026-12-19) to show "Regulatory and Compliance" instead of
"Head of Regulatory and Compliance". Only the displayed label changes; the
position code head_regulatory_compliance, its rank and all data stay the same.

Scope: db/migrations/0035_regulatory_compliance_label.sql (committee_public_v
position_label); the label in web/src/lib/live.ts and
web/src/app/admin/committees/committees-form.tsx; updated expectation in
db/tests/04_committees_leadership/t04_view_order.sql.
