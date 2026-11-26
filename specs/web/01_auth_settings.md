# FE-01 Account pages and admin Settings page

Purpose
Give people the screens for BE-02 (accounts) and give the super admin the
Settings page for BE-03, so the mail account, SSLCommerz store and manual
payment details are entered by the admin on the website.

Scope
- web/src/lib/api.ts                 fetch helper (credentials: include,
                                     NEXT_PUBLIC_API_URL, default
                                     https://api.dcaban.org), getMe, queryParam
- web/src/components/auth-forms.tsx  LoginForm, RegisterForm, ForgotForm,
                                     ResetForm, VerifyEmail
- web/src/app/{login,register,forgot-password,reset-password,verify-email}/page.tsx
- web/src/app/admin/settings/{page.tsx,settings-form.tsx}
- web/src/app/admin/dashboard.tsx    "Integrations" chip links to Settings
Style: existing classes (PageHead, card, field, btn, mini, tag, grid g2) -
no redesign.

Behaviour
- Sign in: on success goes to ?next= (same-site paths only), else /member for
  members and /admin for staff. Errors from the API are shown as sent.
- Register: shows the API's neutral message ("If this email can be used...").
- Reset password: token from ?token=, password typed twice, then Sign in.
- Verify email: posts ?token= on load and shows the result.
- Settings: signed-out -> sign-in link; not super_admin -> "only a super
  admin"; super_admin -> three cards (Email sending, SSLCommerz online
  payments, Manual payments). Each field shows set / not set, last change and
  who made it; Save and Clear per field. Passwords are type=password, never
  pre-filled ("Saved. Type a new value to replace it"). "Send a test email to
  me" calls the test endpoint and shows the mail server's answer.

Acceptance: npm run build passes; deployed; /login, /register,
/forgot-password, /reset-password, /verify-email, /admin/settings return 200;
the API answers the CORS preflight from https://dcaban.org with credentials.
