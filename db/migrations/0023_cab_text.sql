-- DB-19 CAB page text (specs/db/19_cab_text.md): the owner's text replaces the original description of
-- partner organization cab. Applied by db/migrate.sh as dcenter_migrator inside one transaction.

UPDATE dcab.partner_organizations
SET short_text = 'Congratulations and Welcome to Cloud Association of Bangladesh!' || chr(10) || chr(10)
                 || 'The Cloud Association is a Bangladesh, nonprofit member organization that shall promote the '
                 || 'development of cloud computing technology and related matters.'
WHERE slug = 'cab'
  AND short_text = 'An association for the cloud computing community of Bangladesh, bringing professionals, companies and learners together around cloud technology.';
