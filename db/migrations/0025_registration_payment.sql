-- DB-20 Registration with or without payment (specs/db/20_registration_payment.md).
-- Admins choose per membership type whether registering needs a payment. The fee amount is kept
-- either way; a new application in a type without payment gets fee 0.
-- Applied by db/migrate.sh as dcenter_migrator inside one transaction.

ALTER TABLE dcab.membership_categories
  ADD COLUMN payment_required boolean NOT NULL DEFAULT true;

CREATE OR REPLACE FUNCTION dcab.membership_applications_fill_fee() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.fee_poisha IS NULL THEN
    SELECT CASE WHEN c.payment_required THEN c.fee_poisha ELSE 0 END INTO NEW.fee_poisha
      FROM dcab.membership_categories c WHERE c.id = NEW.category_id;
  END IF;
  RETURN NEW;
END
$$;
