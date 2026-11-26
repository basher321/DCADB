# DB-04 Committees and leadership

Purpose
Store DCAB's central, sub and divisional committees and the people on them,
with position, photo, bio and optional public contact details, so the public
Leadership and Committees pages and the admin "Committee management" module
can show them in the association's serial order. Changes go live as soon as
the admin saves; people who leave are kept as former, never deleted.

Scope
- db/migrations/0009_committees_leadership.sql  two tables, a rank function,
  one public view, indexes, triggers, guards, grants.
- db/tests/04_committees_leadership/t01..t08.sql
No change to earlier migrations. No sample committees or people.

Contract (schema dcab; CLAUDE.md conventions; storage_key rule as DB-03/0004)

Positions, in website serial order (rank):
  1 founder_president   Founder & President
  2 sr_vice_president   Sr. Vice President
  3 vice_president      Vice President
  4 director            Director
  5 adviser             Advisers
  6 general_secretary   General Secretary
  7 joint_secretary     Joint Secretary
  8 treasurer           Treasurer
  9 executive_member    Executive Member   (added: shown on the reference page)
 10 founding_member     Founding Members
 11 convener            Convener           (sub and divisional committees)
 12 member              Member             (sub and divisional committees)
dcab.committee_position_rank(text) RETURNS integer, IMMUTABLE, gives the rank
(NULL for unknown values).

1. committees
   id uuid PK; slug text NOT NULL UNIQUE '^[a-z0-9-]{3,80}$';
   name text NOT NULL 3..160; kind text NOT NULL CHECK in (central, sub,
   divisional); division text NULL (division list); description text NULL
   <= 2000; term_start date NULL; term_end date NULL, CHECK >= term_start;
   is_active boolean NOT NULL DEFAULT true; display_order integer NOT NULL
   DEFAULT 0; created_by, updated_by uuid NULL FK users (indexed);
   created_at, updated_at (trigger).
   CHECK ((kind = 'divisional') = (division IS NOT NULL)).
   Partial UNIQUE (kind) WHERE kind = 'central' AND is_active: one active
   central committee.

2. committee_members
   id uuid PK; committee_id uuid NOT NULL FK committees; member_id uuid NULL
   FK members (indexed; NULL for advisers who are not members);
   full_name text NOT NULL 2..120; position text NOT NULL CHECK in the list
   above; position_order integer NOT NULL DEFAULT 0 (admin order within a
   position); designation text NULL <= 160 (job title / organisation line);
   bio text NULL <= 2000; photo_storage_key text NULL (storage_key rule);
   public_email text NULL (users email pattern); public_phone text NULL
   ('^\+8801[3-9][0-9]{8}$'); status text NOT NULL DEFAULT 'active' CHECK in
   (active, former); joined_on date NULL; left_on date NULL, CHECK >=
   joined_on; created_by, updated_by uuid NULL FK users (indexed);
   created_at, updated_at (trigger).
   CHECK ((status = 'former') = (left_on IS NOT NULL)).
   Index (committee_id, status, position_order).

3. View committee_public_v
   committee_slug, committee_name, committee_kind, division, committee_order,
   person_id,
   full_name, position, position_label, position_rank, position_order,
   designation, bio, photo_storage_key, public_email, public_phone.
   Rows: active people of active committees. Never member_id, created_by,
   updated_by. The website orders by committee display_order, position_rank,
   position_order, full_name.

Grants and guards
- Default privileges: dcenter_app SELECT, INSERT, UPDATE. No DELETE.
- _guard_truncate and _guard_owner_only (DELETE) on both tables (CLAUDE.md).
- EXECUTE on committee_position_rank to dcenter_app.

Functional rules
- The website always lists positions in the serial order above; within a
  position the admin's position_order decides, then name.
- Leaving a committee sets status former and left_on; rows are never deleted.
- A divisional committee always names its division; others never do.

Tests (db/tests/04_committees_leadership)
- t01 columns of both tables and the view.
- t02 CHECKs reject: kind 'club', divisional without division, central with
  division, position 'chairman', former without left_on, bad slug, phone
  '01712345678', email 'x', left_on before joined_on.
- t03 a second active central committee fails; an inactive one is allowed.
- t04 view order: people inserted in reverse get ranks in serial order;
  position_order sorts within a position; labels match the list.
- t05 view hides former people and inactive committees; has no member_id,
  created_by, updated_by column.
- t06 insufficient_privilege on DELETE and TRUNCATE ... CASCADE of both tables.
- t07 updated_at changes on both tables.
- t08 with enable_seqscan off: committee by slug and active people of one
  committee use an index.
Regression: all earlier folders.

Acceptance
- Staging dry run shows only 0009 pending; applies; all folders pass;
  0 committees afterwards. Commit, then live.
