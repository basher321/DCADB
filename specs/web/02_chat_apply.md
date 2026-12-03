# FE-02 Membership application by conversation in the AI assistant

Purpose
The AI assistant's "Apply" buttons start the membership application as a
conversation instead of opening the form: the assistant asks one question at
a time, takes text answers and files in the chat, checks each answer for
mismatches and tells the applicant at once, submits when everything is in
order, and then tells the applicant the current status of the application.

Scope
- web/src/components/chat-apply.ts   the conversation (runApply, runStatus)
- web/src/components/chat.tsx        runs it: answers, choice chips, a 📎 file
                                     button, a hidden password input, Pay now
- web/src/app/apply/wizard.tsx       exports DIVISIONS and DOC_KINDS (no
                                     behaviour change)
No API, database or migration change: the chat uses the applicant routes the
/apply form uses (specs/backend/04_applications.md, 15_apply_flow.md),
/v1/auth/login, /v1/auth/register, /v1/membership/categories and
/v1/me/invoices.

Behaviour
- Signed out: asks whether the person has an account. Sign in: email, then
  password (type=password, shown as dots, never logged or repeated). New:
  name, email, mobile (optional), password twice, then "confirm the email,
  then tap Apply again".
- An open application that is no longer editable: the chat shows its status.
  A rejected or withdrawn one: status, then "start a new application?".
  An editable one (draft, correction requested, eligibility failed): resumes
  it, shows the admin's correction note, asks only for what is missing.
- New application: membership type (preselected by the button that started
  it), then full name, profession, organization, designation, city,
  division, years of experience, education. Optional fields offer Skip.
  Saved as a draft (POST /v1/applications); a field the API refuses is asked
  again.
- Mismatch checks, each told to the applicant at once:
  - name differs from the account name (must match the national ID);
  - city is a district of another division than the one chosen (64
    districts, common spellings);
  - Life membership with fewer than 10 years of experience (type the number
    again or choose another type);
  - file not a PDF or picture, larger than 5 MB, a photo sent as a PDF, the
    same file used for two documents (SHA-256 in the browser), a file name
    that looks like another document kind (asks to confirm);
  - documents an admin did not accept: their note, then a new upload (the
    old one is removed after the new one is stored).
- Then the required documents of the type, one by one, then the server's
  eligibility check (GET .../eligibility); anything still missing is asked.
- When nothing is missing: a summary, then Submit / Change something / Stop.
  Only Submit sends it. After submit the chat shows the status, the next
  step and, when a fee is due, a Pay now button for the open invoice.
- "my application status" (or "application status", Bangla
  "আবেদনের অবস্থা") in the chat answers with the signed-in applicant's
  current status.
- "stop" or "cancel" ends the conversation; saved answers stay as a draft.
  "Use the form instead" opens the existing form inside the chat.
- No document or answer is sent to an AI provider.
