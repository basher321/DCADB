# DB-11 Outbox payload (for the backend guide's BE-02)

Purpose: the owner's BE-02 guide requires that no one-time code is ever stored
readable: links in queued emails are encrypted in a payload (link_enc), and
account emails are marked is_mandatory. DB-08 here had no payload column.

Scope: db/migrations/0015_outbox_payload.sql,
db/tests/11_outbox_payload/t01_payload.sql, and
db/tests/08_notifications_contact_settings/t01_columns.sql (lists the two new
columns).

Contract (dcab.outbound_messages, additive)
- payload jsonb NOT NULL DEFAULT '{}', CHECK is a JSON object.
- is_mandatory boolean NOT NULL DEFAULT false.
- CHECK body !~ 'token=[A-Za-z0-9_-]{20,}' (added NOT VALID, then VALIDATED):
  a raw one-time link can never be stored in a body; bodies use {link}.

Tests: t01 payload must be an object; a raw token link in a body is refused;
placeholder + link_enc accepted; is_mandatory defaults to false. Regression:
all folders.
