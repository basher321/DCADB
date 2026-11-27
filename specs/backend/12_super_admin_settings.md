# BE-12 Super admin Settings page: brand, signature, payments, mail, Claude

Purpose
The owner asked (2026-11-27) for one Settings page, for the super admin only,
where logo, images, brand, signature, payment gateway and LLM integration can
be set. Owner decision: the LLM is Claude; the assistant keeps its keyword
answers first and asks Claude only when no keyword matches.

Scope
- DB-14 (specs/db/14_settings_ext.md): integration keys llm.enabled,
  llm.model, llm.api_key (secret), brand.signature_key,
  brand.signatory_name, brand.signatory_title.
- api/app/settings_admin.py: the keys above (super admin; secrets never
  returned); POST/GET /v1/admin/settings/signature (PNG or JPEG up to 2 MB,
  stored privately, never public); POST /v1/admin/settings/llm/test.
- api/app/services/llm_service.py: one Claude request (Anthropic Python SDK,
  default model claude-opus-5-5, effort low, server-side refusal fallback
  where the model supports it, 20 s timeout, 1 retry); any error or refusal
  returns nothing and the fixed answer is used.
- api/app/services/assistant_service.py: unmatched question -> stored as
  before, then Claude (when enabled) with DCAB facts (live fees and events,
  staff answers) as its only material.
- api/app/services/settings_service.py: public site settings brand.logo_url,
  brand.logo_white_url, brand.favicon_url, brand.share_image_url (uploaded
  media /v1/media/<id> or https) and brand.primary_color,
  brand.accent_color (#rrggbb).
- api/app/services/certificate_pdf.py, certificate_service.py: newly made
  certificate PDFs carry the signature image, name and title when set.
- api/requirements.txt: anthropic==2.14.0.
- api/tests/test_super_admin_settings.py.
- web: the Settings page (super admin) with tabs Brand, Signature, Payments,
  Mail, AI assistant.

Rules
- Only the question text goes to Claude, and only when the super admin has
  turned it on; the key is encrypted at rest and never shown or logged.
- Logs record "llm" or "fallback", never the question or the answer.
- Every change is audited (settings.updated, settings.llm_tested).

Tests: keys super admin only, secret never returned, bad values 422;
signature upload private, shown to the super admin, printed on certificates,
PDF refused; brand settings shapes and public; Claude used only when enabled
and unmatched (keyword answers never sent); request shape (model, effort,
fallbacks) and refusal/connection failures; test endpoint 409/200/502. No
test calls the network.
