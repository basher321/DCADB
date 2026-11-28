-- DB-17 BITPFC page text (specs/db/17_bitpfc_text.md): the owner's welcome text is added after the
-- existing one-line description of partner organization bitpfc. Applied by db/migrate.sh as
-- dcenter_migrator inside one transaction.

UPDATE dcab.partner_organizations
SET short_text = short_text || E'

' || $t$Congratulations and Welcome to Bangladesh ICT Professional Friends Club!

Bangladesh ICT Professional Friends Club is a non-profit organization.

The members of this group are ICT infrastructure and engineers, application experts and security specialists from various sectors and industries.

The objective of this group is to bring together the community to enable the following objectives :

1. Share information on cutting edge technologies
2. Share information and case studies on products and applications,
3. Share universal best practice templates and implementation notes.
4. Conduct Polls to unravel trends in the ICT industry
5. Post information on Jobs - Available by the organizations and required by the candidates to help both of them find a match quickly.
6. Recognize members contributing to the community, recommend them and provide references.

Please feel free to post, like or comment.

Note: Bangladesh ICT(Information and Communications Technology) Professional Friends Club page is one of the active platforms for ICT(Information and Communications Technology) professionals in the country. Our mission & vision to provide leadership through education, networking and shared ICT knowledge across all sector.$t$
WHERE slug = 'bitpfc'
  AND short_text = 'A professional community that brings IT and ICT professionals of Bangladesh together for networking, knowledge sharing and collaboration.';
