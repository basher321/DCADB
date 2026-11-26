"""Automatic eligibility check (specs/backend/04_applications.md rule 4). Pure function, no SQL.

Document kinds are the DB-03 names: the spec's "certificate" is academic_certificate and
"employment_letter" is employment_proof.
"""

MESSAGES = {
    "full_name": "Enter your full name.",
    "city": "Enter your city.",
    "division": "Choose your division.",
    "profession": "Enter your profession.",
    "organization": "Enter your organization.",
    "national_id": "Upload a photo of your national ID card.",
    "photo": "Upload a recent photo of yourself.",
    "student_id": "Upload your student ID card.",
    "proof": "Upload an academic certificate or an employment letter.",
    "experience": "Life membership needs at least 10 years of experience.",
}


def check(category_code: str, fields: dict, document_kinds: list[str]) -> list[str]:
    """fields: full_name, city, division, profession, organization, experience_years.
    document_kinds: kinds of documents that are not replaced and not rejected.
    Returns the plain messages of what is missing (empty list = eligible)."""
    missing = []

    def need(field):
        value = fields.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            missing.append(MESSAGES[field])

    kinds = set(document_kinds)
    for field in ("full_name", "city", "division"):
        need(field)
    for kind in ("national_id", "photo"):
        if kind not in kinds:
            missing.append(MESSAGES[kind])
    if category_code == "student" and "student_id" not in kinds:
        missing.append(MESSAGES["student_id"])
    if category_code in ("professional", "life"):
        need("profession")
        need("organization")
        if not kinds & {"academic_certificate", "employment_proof"}:
            missing.append(MESSAGES["proof"])
    if category_code == "life" and (fields.get("experience_years") or 0) < 10:
        missing.append(MESSAGES["experience"])
    return missing
