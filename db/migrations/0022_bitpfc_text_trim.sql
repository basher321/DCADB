-- DB-18 BITPFC page text (specs/db/18_bitpfc_text_trim.md): the owner asked to remove the original
-- one-line description; the text now starts with their welcome text. Applied by db/migrate.sh as
-- dcenter_migrator inside one transaction.

UPDATE dcab.partner_organizations
SET short_text = substr(short_text, char_length('A professional community that brings IT and ICT professionals of Bangladesh together for networking, knowledge sharing and collaboration.') + 3)
WHERE slug = 'bitpfc'
  AND left(short_text, char_length('A professional community that brings IT and ICT professionals of Bangladesh together for networking, knowledge sharing and collaboration.') + 2) = 'A professional community that brings IT and ICT professionals of Bangladesh together for networking, knowledge sharing and collaboration.' || chr(10) || chr(10);
