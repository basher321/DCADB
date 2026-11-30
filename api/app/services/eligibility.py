"""Automatic eligibility check (specs/backend/04_applications.md rule 4). Pure function, no SQL.

Documents come from the membership type's required_document_kinds, which admins set in
Website content -> Membership types (specs/backend/15_apply_flow.md); the field rules stay as before.
"""

MESSAGES = {
    "full_name": "Enter your full name.",
    "city": "Enter your city.",
    "division": "Choose your division.",
    "profession": "Enter your profession.",
    "organization": "Enter your organization.",
    "experience": "Life membership needs at least 10 years of experience.",
}
DOCUMENT_MESSAGES = {
    "photo": "Upload a recent photo of yourself.",
    "national_id": "Upload a photo of your national ID card.",
    "passport": "Upload your passport.",
    "student_id": "Upload your student ID card.",
    "employment_proof": "Upload an employment letter or other proof of employment.",
    "academic_certificate": "Upload your academic certificate.",
    "trade_license": "Upload your trade licence.",
    "recommendation_letter": "Upload a recommendation letter.",
    "other": "Upload the other document this membership type asks for.",
}


def check(category_code: str, fields: dict, document_kinds: list[str], required_kinds: list[str]) -> list[str]:
    """fields: full_name, city, division, profession, organization, experience_years.
    document_kinds: kinds of documents that are not replaced and not rejected.
    required_kinds: the membership type's required_document_kinds.
    Returns the plain messages of what is missing (empty list = eligible)."""
    missing = []

    def need(field):
        value = fields.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            missing.append(MESSAGES[field])

    for field in ("full_name", "city", "division"):
        need(field)
    if category_code in ("professional", "life"):
        need("profession")
        need("organization")
    kinds = set(document_kinds)
    for kind in required_kinds or []:
        if kind not in kinds:
            missing.append(DOCUMENT_MESSAGES.get(kind, f"Upload your {kind.replace('_', ' ')}."))
    if category_code == "life" and (fields.get("experience_years") or 0) < 10:
        missing.append(MESSAGES["experience"])
    return missing
