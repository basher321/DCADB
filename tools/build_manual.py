"""Build the DCAB user manual (docs/DCAB_User_Manual.pdf) from docs/manual/img/*.png.

usage: python tools/build_manual.py
Screenshots are taken from the live and staging websites (staging shows made-up sample data).
"""
import pathlib

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, ListFlowable, ListItem, PageBreak, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)
from reportlab.platypus.tableofcontents import TableOfContents

ROOT = pathlib.Path(__file__).resolve().parent.parent
IMG = ROOT / "docs" / "manual" / "img"
OUT = ROOT / "docs" / "DCAB_User_Manual.pdf"
VERSION = "Version 1.1 · November 2026"

pdfmetrics.registerFont(TTFont("Body", "C:/Windows/Fonts/segoeui.ttf"))
pdfmetrics.registerFont(TTFont("Bold", "C:/Windows/Fonts/segoeuib.ttf"))
pdfmetrics.registerFont(TTFont("Bangla", "C:/Windows/Fonts/Nirmala.ttc", subfontIndex=0))
pdfmetrics.registerFontFamily("Body", normal="Body", bold="Bold", italic="Body", boldItalic="Bold")

NAVY, ORANGE, BLUE, GREEN, MUTE, LINE = (colors.HexColor(c) for c in
                                         ("#13294b", "#f47b20", "#1f5fae", "#1b6b5f", "#5d6b85", "#dbe3ef"))
TK = '<font name="Bangla">৳</font>'

ss = {
    "body": ParagraphStyle("body", fontName="Body", fontSize=10.2, leading=15, spaceAfter=6),
    "h1": ParagraphStyle("h1", fontName="Bold", fontSize=20, leading=25, textColor=NAVY, spaceBefore=4, spaceAfter=10),
    "h2": ParagraphStyle("h2", fontName="Bold", fontSize=13.5, leading=18, textColor=BLUE, spaceBefore=10, spaceAfter=5,
                         keepWithNext=1),
    "small": ParagraphStyle("small", fontName="Body", fontSize=8.5, leading=11, textColor=MUTE),
    "caption": ParagraphStyle("caption", fontName="Body", fontSize=8.5, leading=11, textColor=MUTE, alignment=TA_CENTER,
                              spaceAfter=10),
    "note": ParagraphStyle("note", fontName="Body", fontSize=9.6, leading=14),
    "cell": ParagraphStyle("cell", fontName="Body", fontSize=9, leading=12),
    "cellb": ParagraphStyle("cellb", fontName="Bold", fontSize=9, leading=12, textColor=colors.white),
    "toc1": ParagraphStyle("toc1", fontName="Body", fontSize=11, leading=18),
}


class Doc(SimpleDocTemplate):
    def afterFlowable(self, f):
        if isinstance(f, Paragraph) and f.style.name == "h1" and f.getPlainText() != "Contents":
            self.notify("TOCEntry", (0, f.getPlainText(), self.page))


def P(text, style="body"):
    return Paragraph(text, ss[style])


def H1(text):
    return P(text, "h1")


def H2(text):
    return P(text, "h2")


def bind_headings(story):
    """Keep every sub-heading on the same page as the block that follows it."""
    out, i = [], 0
    while i < len(story):
        f = story[i]
        if isinstance(f, Paragraph) and f.style.name == "h2" and i + 1 < len(story):
            nxt = story[i + 1]
            out.append(KeepTogether([f] + (list(nxt._content) if isinstance(nxt, KeepTogether) else [nxt])))
            i += 2
        else:
            out.append(f)
            i += 1
    return out


def bullets(items, numbered=False):
    return ListFlowable([ListItem(P(t), leftIndent=12, value=None) for t in items],
                        bulletType="1" if numbered else "bullet", start="1" if numbered else None,
                        bulletFontName="Body", bulletFontSize=9.5, leftIndent=14, spaceAfter=6)


def shot(name, caption, width=170 * mm, crop_note=""):
    path = IMG / f"{name}.png"
    from PIL import Image as PI
    w, h = PI.open(path).size
    img = Image(str(path), width=width, height=width * h / w)
    img.hAlign = "CENTER"
    t = Table([[img]], style=[("BOX", (0, 0), (-1, -1), 0.6, LINE), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                              ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                              ("BOTTOMPADDING", (0, 0), (-1, -1), 0)])
    return KeepTogether([Spacer(1, 4), t, P(caption + crop_note, "caption")])


def box(title, text, colour=ORANGE):
    t = Table([[P(f"<b>{title}</b><br/>{text}", "note")]], colWidths=[170 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fff4e8") if colour == ORANGE else colors.HexColor("#eaf1fb")),
                           ("LINEBEFORE", (0, 0), (0, -1), 3, colour), ("LEFTPADDING", (0, 0), (-1, -1), 10),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 10), ("TOPPADDING", (0, 0), (-1, -1), 7),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    return KeepTogether([Spacer(1, 4), t, Spacer(1, 8)])


def table(rows, widths, head=True):
    data = [[P(c, "cellb" if head and i == 0 else "cell") for c in r] for i, r in enumerate(rows)]
    t = Table(data, colWidths=widths, repeatRows=1 if head else 0)
    style = [("GRID", (0, 0), (-1, -1), 0.5, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
             ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
    if head:
        style += [("BACKGROUND", (0, 0), (-1, 0), NAVY)]
    style += [("BACKGROUND", (0, i), (-1, i), colors.HexColor("#f5f8fc")) for i in range(2, len(rows), 2)]
    t.setStyle(TableStyle(style))
    return KeepTogether([t, Spacer(1, 10)])


def page_frame(canvas, doc):
    canvas.saveState()
    w, h = A4
    canvas.setFillColor(ORANGE)
    canvas.rect(0, h - 6, w * 0.45, 6, stroke=0, fill=1)
    canvas.setFillColor(BLUE)
    canvas.rect(w * 0.45, h - 6, w * 0.55, 6, stroke=0, fill=1)
    canvas.setFont("Body", 8)
    canvas.setFillColor(MUTE)
    canvas.drawString(20 * mm, 12 * mm, "DCAB Website and Member Portal · User Manual")
    canvas.drawRightString(w - 20 * mm, 12 * mm, f"Page {doc.page}")
    canvas.restoreState()


def cover(canvas, doc):
    canvas.saveState()
    w, h = A4
    canvas.setFillColor(NAVY)
    canvas.rect(0, 0, w, h, stroke=0, fill=1)
    canvas.setFillColor(ORANGE)
    canvas.rect(0, h * 0.30, w * 0.5, 8, stroke=0, fill=1)
    canvas.setFillColor(BLUE)
    canvas.rect(w * 0.5, h * 0.30, w * 0.5, 8, stroke=0, fill=1)
    logo = ROOT / "web" / "public" / "logo-white.png"
    if logo.is_file():
        canvas.drawImage(str(logo), 20 * mm, h - 62 * mm, width=70 * mm, height=26 * mm, preserveAspectRatio=True, mask="auto")
    canvas.setFillColor(colors.white)
    canvas.setFont("Bold", 34)
    canvas.drawString(20 * mm, h * 0.56, "User Manual")
    canvas.setFont("Body", 15)
    canvas.drawString(20 * mm, h * 0.56 - 13 * mm, "DCAB website, member portal and admin portal")
    canvas.setFont("Body", 11)
    canvas.setFillColor(colors.HexColor("#c4d4ee"))
    canvas.drawString(20 * mm, h * 0.56 - 23 * mm, "For visitors, applicants, members, staff and the super admin")
    canvas.drawString(20 * mm, h * 0.22, "Data Center Association of Bangladesh")
    canvas.drawString(20 * mm, h * 0.22 - 7 * mm, "https://dcaban.org")
    canvas.setFont("Body", 9)
    canvas.drawString(20 * mm, 18 * mm, VERSION)
    canvas.restoreState()


def build():
    story = [Spacer(1, 1), PageBreak()]

    # Contents ----------------------------------------------------------------------------------------------------
    story += [P("Contents", "h1")]
    toc = TableOfContents()
    toc.levelStyles = [ss["toc1"]]
    story += [toc, PageBreak()]

    # 1 ------------------------------------------------------------------------------------------------------------
    story += [H1("1. About this manual"),
              P("This manual explains how to use the website of the Data Center Association of Bangladesh (DCAB) at "
                "<b>https://dcaban.org</b>. Each chapter is written for one kind of user, so you only need to read the "
                "parts that apply to you."),
              table([["Who you are", "What you can do", "Read chapters"],
                     ["Visitor (no account)", "Read about DCAB, see fees, events, news and the member directory, ask the "
                      "assistant, send a message", "2, 3"],
                     ["Applicant", "Create an account, apply for membership, upload documents, pay the fee", "2, 4, 5"],
                     ["Member", "Digital ID with QR code, renewals, invoices and receipts, events, certificates, "
                      "notifications", "2, 6"],
                     ["Content editor", "Admin dashboard (members, events, inbox)", "7, 8"],
                     ["Finance", "Admin dashboard (members and money), financial reports", "7, 8"],
                     ["Admin", "Everything above, plus approving or rejecting applications and the audit log", "7, 8"],
                     ["Super admin", "Everything, plus the Settings page: brand, banners, signature, payments, "
                      "email and the AI assistant", "7, 8, 9"]],
                    [38 * mm, 102 * mm, 30 * mm]),
              box("Good to know", "The screenshots of the member and admin portals come from the DCAB test site and show "
                  "made-up sample people and numbers. Your screens show your own data."),
              H2("The website at a glance"),
              bullets(["<b>Address:</b> https://dcaban.org (always check for the padlock in your browser).",
                       "<b>Works on</b> computers, tablets and phones; on a phone the menu opens with the ☰ button.",
                       "<b>Times and dates</b> are shown in Bangladesh time.",
                       f"<b>Money</b> is shown in Bangladeshi taka ({TK})."]),
              PageBreak()]

    # 2 ------------------------------------------------------------------------------------------------------------
    story += [H1("2. Finding your way around"),
              P("Every page has the same header at the top and footer at the bottom."),
              shot("menu_top", "The header: logo (back to the home page), the main menu and the account button on the right."),
              table([["Menu", "Pages inside it"],
                     ["Home", "The home page"],
                     ["Organization", "About · Leadership · Committees · Cloud Association of Bangladesh · Bangladesh ICT "
                      "Professional Friends Club"],
                     ["Membership", "Types and fees · Member directory · Apply online"],
                     ["Community", "Events · Training"],
                     ["Resources", "Publications · News and notices · Gallery · Partners"],
                     ["Portals", "Member portal · Admin portal · Online services"],
                     ["Contact", "Office address, map and the message form"]], [38 * mm, 132 * mm]),
              H2("The account button"),
              P("Click the round person icon at the top right. When you are signed out it offers <b>Join now</b> (apply "
                "for membership) and <b>Member login</b>. When you are signed in it shows your name, a link to your "
                "portal (members) or the admin portal (staff), <b>Settings</b> for the super admin, and <b>Sign out</b>."),
              H2("The footer"),
              P("The footer repeats the main links, shows the office address and contact details, a link to DCAB on "
                "LinkedIn and a shortcut to the gallery."),
              H2("Ask DCAB Assistant (the AI button)"),
              P(f"The orange-and-blue <b>AI</b> button at the bottom right opens a chat. Ask about fees, renewal, the "
                f"digital ID, events or applications, in English or Bangla (for example <font name='Bangla'>ফি কত</font>). "
                f"Fees and events are always read live from the website, so the answer is current."),
              shot("chat", "The assistant answering 'what are the fees'."),
              PageBreak()]

    # 3 ------------------------------------------------------------------------------------------------------------
    story += [H1("3. Using the website as a visitor"),
              P("You do not need an account to read the website."),
              shot("home_cards", "Part of the home page: join DCAB, the sample digital ID card and quick numbers."),
              table([["Page", "What it shows"],
                     ["Home", "Banners, membership statistics, latest updates, featured events, the leadership, member "
                      "benefits and announcements"],
                     ["About", "DCAB's vision, mission, objective and history"],
                     ["Leadership / Committees", "The people and committees that guide DCAB"],
                     ["Membership", "Every membership type with its fee, eligibility and benefits; click a type to apply"],
                     ["Member directory", "Search approved members by name, city or profession (members choose whether "
                      "to be listed)"],
                     ["Events / Training", "Upcoming events and courses; register or enrol after signing in"],
                     ["Publications / News / Gallery / Partners", "Reports and PDFs, announcements, photos and videos, "
                      "and our partners"],
                     ["Contact", "Send a message to the DCAB office"]], [45 * mm, 125 * mm]),
              shot("membership", "Membership types and fees. Click a card to start an application for that type."),
              H2("Sending a message (Contact page)"),
              bullets(["Open <b>Contact</b> from the menu.", "Enter your name, email address and message (phone and "
                       "subject are optional).", "Click <b>Send message</b>. You see 'Thank you. We will get back to you "
                       "soon.' and receive a confirmation email.",
                       "To prevent spam, one internet connection can send at most 5 messages per hour."], numbered=True),
              H2("Checking a member or certificate"),
              P("Every digital ID and certificate has a QR code. Scanning it with a phone camera opens a page on "
                "dcaban.org that confirms whether the membership or certificate is valid. No account is needed."),
              PageBreak()]

    # 4 ------------------------------------------------------------------------------------------------------------
    story += [H1("4. Your account"),
              H2("Create an account"),
              bullets(["Click the account button, then <b>Join now</b>, or open <b>Membership → Apply online</b> and "
                       "click <b>Create an account</b>.",
                       "Enter your full name, email address, an optional Bangladesh mobile number (for example "
                       "01712345678) and a password.",
                       "Click <b>Create account</b>. We send an email with a confirmation link.",
                       "Open the email and click the link. The page says 'Your email is confirmed'. You can now sign in."],
                      numbered=True),
              shot("register", "Creating an account."),
              H2("Sign in and sign out"),
              P("Click the account button, then <b>Member login</b>. Enter your email and password and click <b>Sign "
                "in</b>. Members go to the member portal and staff to the admin portal. To sign out, click the account "
                "button and choose <b>Sign out</b>. Always sign out on shared computers. A session ends by itself after "
                "7 days. Staff can also use the staff page, <b>https://dcaban.org/staff</b>, which asks only for the "
                "user name (the email address) and password (chapter 7)."),
              H2("Forgotten password"),
              P("On the sign-in page click <b>Forgot your password?</b>, enter your email and open the link we send. "
                "Choose a new password. For your safety, sign-in is paused for a while after several wrong passwords."),
              box("Password tips", "Use at least 10 characters (the website requires this), do not reuse a password from another website and never "
                  "share it. DCAB staff will never ask for your password."),
              PageBreak()]

    # 5 ------------------------------------------------------------------------------------------------------------
    story += [H1("5. Applying for membership"),
              P("The application has six steps shown at the top of the page. You can stop at any time and continue "
                "later: your progress is saved."),
              shot("apply_start", "The application steps. Visitors are asked to create an account or sign in first."),
              table([["Step", "What to do"],
                     ["1. Create account", "Sign in (or create an account, chapter 4)."],
                     ["2. Application form", "Choose the membership type and fill in your name, profession, organization, "
                      "designation, city, division, years of experience and education. Click <b>Save and continue</b>."],
                     ["3. Upload documents", "Choose the document type (photo, national ID, passport, student ID, "
                      "employment proof, academic certificate, ...) and click <b>Choose file</b>. PDF, JPG or PNG up to "
                      "5 MB each. Upload everything your membership type asks for."],
                     ["4. Eligibility check", "Click <b>Submit application</b>. The website checks your details against "
                      "the rules of the membership type. If something is missing you see why and can correct it."],
                     ["5. Payment", "Click <b>Pay now</b> to pay the fee securely through SSLCommerz with bKash, Nagad, "
                      "Rocket or a card. You come back to the website after paying."],
                     ["6. Review", "An admin reviews your application, usually within 2 working days. You get an email "
                      "and a notification with the result."]], [38 * mm, 132 * mm]),
              H2("If DCAB asks for a correction"),
              P("Your application shows 'Correction requested' with the reason. Open <b>Apply online</b>, change the "
                "form or upload the missing document, and submit again."),
              H2("After approval"),
              P("Your member number is created, your QR digital ID is ready and the member portal opens for you "
                "(chapter 6). If you chose to be listed, you appear in the member directory."),
              PageBreak()]

    # 6 ------------------------------------------------------------------------------------------------------------
    story += [H1("6. The member portal"),
              P("Open it from the account button (<b>My portal</b>) or <b>Portals → Member portal</b>. The tabs on the "
                "left take you to each part."),
              shot("member_overview", "Overview: days left in your membership, your next event and unread notifications."),
              table([["Tab", "What you can do"],
                     ["Overview", "See your membership status, days left, next event and how many invoices are waiting"],
                     ["My profile", "Change profession, organization, designation, city and short bio, and choose whether "
                      "you appear in the member directory. Fill in only what you want to change, then <b>Save changes</b>"],
                     ["Membership", "See your category and expiry date; <b>Renew membership</b> (pay the renewal "
                      "invoice) or <b>Request upgrade</b> to another category"],
                     ["Digital ID", "Your ID card with QR code; <b>Download QR</b> or <b>Copy verification link</b> to "
                      "share it"],
                     ["Finance", "All invoices; <b>Pay now</b> for open ones and <b>Receipt</b> (PDF) for paid ones"],
                     ["Events", "Your event registrations with ticket codes; pay, cancel or join online events"],
                     ["Certificates", "Download certificate PDFs, or <b>Get my membership certificate</b>"],
                     ["Notifications", "Messages from DCAB; <b>Mark all as read</b>"]], [32 * mm, 138 * mm]),
              shot("member_id", "Digital ID: anyone can scan the QR code to confirm your membership is valid."),
              shot("member_finance", "Finance: pay open invoices and download receipts."),
              H2("Renewing your membership"),
              bullets(["Open <b>Membership</b>.", "Click <b>Renew membership</b>. An invoice is made and the payment "
                       "page opens.", "Pay. Your new expiry date appears straight away and you get a receipt.",
                       "We remind you by email 30 days and 7 days before your membership ends. Life members never "
                       "renew."], numbered=True),
              H2("Registering for an event or course"),
              P("Open <b>Community → Events</b> (or Training) and click <b>Register</b> (or Enrol). Free places are "
                "confirmed at once; paid places are held while you pay. If an event is full you see 'event is full'. "
                "Your tickets are under <b>Events</b> in the portal."),
              PageBreak()]

    # 7 ------------------------------------------------------------------------------------------------------------
    story += [H1("7. Staff roles and permissions"),
              P("DCAB staff sign in with their own accounts. What each person sees depends on their role. The website "
                "checks permissions on the server, so a hidden button can never be used to get around them."),
              table([["Area", "Content editor", "Finance", "Admin", "Super admin"],
                     ["Admin dashboard", "Members, events, inbox", "Members, money", "All sections", "All sections"],
                     ["Approve or reject applications", "-", "-", "Yes", "Yes"],
                     ["Member list", "-", "Yes", "Yes", "Yes"],
                     ["Payments, invoices, finance reports", "-", "Yes", "Yes", "Yes"],
                     ["News, pages, events, gallery, contact inbox, assistant answers", "Yes", "-", "Yes", "Yes"],
                     ["Membership growth, applications, divisions reports", "-", "-", "Yes", "Yes"],
                     ["Engagement report", "Yes", "-", "Yes", "Yes"],
                     ["Users and audit log", "-", "-", "Yes", "Yes"],
                     ["Settings page (brand, banners, signature, payments, email, AI)", "-", "-", "-", "Yes"]],
                    [62 * mm, 30 * mm, 26 * mm, 24 * mm, 28 * mm]),
              H2("Staff sign in and first-time setup"),
              P("Staff sign in at <b>https://dcaban.org/staff</b> with their user name (their email address) and "
                "password. No member registration is needed. The admin pages also send signed-out visitors there."),
              P("While the website has no super admin yet, the same page shows <b>Set up the website</b>. Enter a user "
                "name (your email address, also used if you forget the password) and a password of at least 10 "
                "characters, then click <b>Create super admin and sign in</b>. This works only once: afterwards the page "
                "is the normal staff sign-in."),
              shot("staff_setup", "The staff page on a new website: setting up the first super admin."),
              H2("Users and staff: giving roles"),
              P("Open the admin dashboard and click <b>Users and staff</b> (or <b>Admin roles</b> under Modules)."),
              shot("users_staff", "Users and staff: invite a staff member and choose each person's role."),
              bullets(["<b>Invite a staff member</b>: enter the name and email, choose the role and click <b>Send "
                       "invitation</b>. The person gets an email to choose their own password (the link works once, for "
                       "72 hours). Invitations are sent once Settings → Mail is filled in.",
                       "<b>Change a role</b>: search for the person and pick the new role in the list. You are asked to "
                       "confirm before anyone becomes an admin or a super admin.",
                       "Only a super admin can give or take away <b>Admin</b> and <b>Super admin</b>; an admin can give "
                       "content editor, finance or member.",
                       "Nobody can change their own role, and the last super admin can never be removed."]),
              PageBreak()]

    # 8 ------------------------------------------------------------------------------------------------------------
    story += [H1("8. The admin portal"),
              P("Open it from the account button (<b>Admin portal</b>) or <b>Portals → Admin portal</b>."),
              shot("admin_dashboard", "The admin dashboard (sample data)."),
              H2("Dashboard cards"),
              bullets(["<b>Active members</b>: members whose membership is active now.",
                       "<b>Pending</b>: applications waiting (submitted, waiting for payment or under review).",
                       "<b>Revenue this month</b>: money received minus refunds this month (admin and finance only).",
                       "<b>Event sign-ups</b>: event registrations made this month.",
                       "<b>Monthly revenue</b>: net income for the last 8 months.",
                       "Numbers refresh about once a minute."]),
              H2("Approving or rejecting an application (admin)"),
              bullets(["Find the person under <b>Pending applications</b>; the line shows the application number, "
                       "category, documents and payment state.",
                       "Click <b>Approve</b>. The member number and digital ID are created, the person is notified by "
                       "email and appears in the directory if they chose to.",
                       "Or click <b>Reject</b> and type the reason (at least 5 characters). The applicant receives it."],
                      numbered=True),
              H2("Modules and reports"),
              P("The <b>Modules</b> section lists every area of the system. <b>Applications</b> jumps to the pending "
                "list and <b>Audit logs</b> to the activity list. Under <b>Reports and analytics</b>, <b>Growth</b>, "
                "<b>Revenue</b> and <b>Engagement</b> download a CSV file for the last 12 months that opens in Excel. "
                "For the super admin, <b>Branding</b> and <b>Integrations</b> open the Settings page."),
              shot("admin_modules", "Modules, report downloads and the audit log."),
              H2("Audit log"),
              P("Every change made by staff is recorded with who did it and when. The newest five are shown at the "
                "bottom of the dashboard."),
              box("Content and finance screens", "In this release, news, pages, events, committees, gallery, payment "
                  "checks and the assistant's answers are managed by the DCAB technical team through the system's admin "
                  "functions; their screens are planned for a later release. Home banners are already managed from "
                  "Settings (chapter 9)."),
              PageBreak()]

    # 9 ------------------------------------------------------------------------------------------------------------
    story += [H1("9. Settings (super admin)"),
              P("Open the account button → <b>Settings</b>, or the button at the top of the admin dashboard. Only the "
                "super admin can open this page. Passwords and keys are stored encrypted and are never shown again: a "
                "saved secret shows 'set'; type a new value to replace it, or click <b>Clear</b>."),
              H2("Brand"),
              shot("settings_brand", "Brand: logos, favicon, share image, name and colours."),
              bullets(["<b>Logo (header)</b>, <b>White logo (footer)</b>, <b>Favicon</b> and <b>Share image</b>: click "
                       "<b>Upload</b> and choose a PNG, JPG or WebP. <b>Use default</b> goes back to the standard logo.",
                       "<b>Organisation name</b>, <b>Short name</b>, <b>Tagline</b>: type and click <b>Save</b>.",
                       "<b>Primary</b> and <b>Accent colour</b>: pick a colour and click <b>Save</b>.",
                       "Changes appear on the website within about a minute."]),
              H2("Home banners"),
              P("Write a short description (and an optional link), then click <b>Add banner</b> and choose an image of "
                "<b>1840 × 690 pixels</b> or a short MP4 video. A new banner shows on the home page straight away."),
              bullets(["Each banner says <b>On the website</b> or <b>Hidden</b>. Click <b>Hide from website</b> or "
                       "<b>Show on website</b> <b>once</b>; every click switches it, and the home page shows the change "
                       "the next time it is opened.",
                       "The slider fills a wide 8:3 frame, so the top and bottom of taller photos are cut off. Crop "
                       "photos to 1840 × 690 before uploading; the page warns you when an image has another shape.",
                       "While no banner is on the website, the home page shows the standard DCAB banners."]),
              H2("Signature"),
              P("Upload a PNG or JPEG of the signature (transparent background works best, up to 2 MB) and enter the "
                "name and title printed under it. The signature is stored privately and printed on certificates made "
                "from then on."),
              shot("settings_signature", "Signature for certificates."),
              H2("Payments"),
              bullets(["<b>SSLCommerz</b>: mode (<b>sandbox</b> for testing, <b>live</b> for real money), store ID and "
                       "store password from your SSLCommerz account. Use sandbox until a test payment has worked.",
                       "<b>Manual payments</b>: the bKash, Nagad and Rocket numbers and bank details shown to members who "
                       "pay by hand."]),
              H2("Mail"),
              P("Enter the email account the website sends from (from cPanel → Email Accounts → Connect Devices): "
                "server, port, security, username, password, sender address and name. Then click <b>Send a test email "
                "to me</b>. Until this is filled in, emails (account confirmations, receipts, replies) wait in the queue "
                "and are sent as soon as the account works."),
              H2("AI assistant"),
              shot("settings_ai", "AI assistant settings."),
              bullets(["Enter your <b>Anthropic API key</b> and click <b>Save</b>.",
                       "Optionally change the <b>Claude model</b> (default claude-opus-5-5).",
                       "Set <b>Let Claude answer ...</b> to <b>true</b> and click <b>Save</b>.",
                       "Click <b>Test Claude with the saved key</b>; a short answer confirms it works."], numbered=True),
              P("The assistant still answers fees, events and the other known topics itself. Only questions it cannot "
                "match go to Claude, together with DCAB's own information; only the question text is sent. Set it to "
                "<b>false</b> to switch Claude off at any time."),
              PageBreak()]

    # 10 -----------------------------------------------------------------------------------------------------------
    story += [H1("10. Help and troubleshooting"),
              table([["Problem", "What to do"],
                     ["I did not get the confirmation email", "Check the spam folder. Wait a few minutes. If it still "
                      "does not arrive, use the Contact page."],
                     ["'Too many attempts' when signing in", "Wait a few minutes and try again, or reset your password."],
                     ["The payment page closed before I finished", "Open the member portal → Finance (or Apply online) and "
                      "click Pay now again. An invoice can be paid only once."],
                     ["I paid but the invoice still shows open", "Payments are checked automatically every 15 minutes. "
                      "If it is still open after an hour, send the transaction ID through the Contact page."],
                     ["'Not eligible' after submitting", "Read the reason shown, correct the form or documents and submit "
                      "again."],
                     ["My name is not in the member directory", "In the member portal → My profile choose 'Show me in "
                      "the member directory' and save."],
                     ["A page says 'Please sign in'", "Your session ended (after 7 days or after signing out). Sign in "
                      "again."],
                     ["Staff: a page says 'This page is for DCAB staff'", "You are signed in with a member account. Sign "
                      "out and sign in with your staff account."],
                     ["'Too many messages from here' on the Contact page", "Wait an hour; one connection can send 5 "
                      "messages per hour."]], [62 * mm, 108 * mm]),
              H2("Privacy and security"),
              bullets(["Your documents and payment proofs are private: only you and authorised staff can open them.",
                       "The website uses HTTPS everywhere, stores passwords in a protected (hashed) form and never "
                       "shows them to anyone.",
                       "Every staff change is recorded in the audit log.",
                       "Backups of the database and uploaded files are made every night."]),
              H2("Contact"),
              P("Data Center Association of Bangladesh · Dhaka, Bangladesh · https://dcaban.org/contact · "
                "LinkedIn: linkedin.com/company/data-center-association-of-bangladesh")]

    doc = Doc(str(OUT), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=20 * mm, bottomMargin=20 * mm,
              title="DCAB User Manual", author="Data Center Association of Bangladesh",
              subject="How to use the DCAB website, member portal and admin portal")
    doc.multiBuild(bind_headings(story), onFirstPage=cover, onLaterPages=page_frame)
    print("written", OUT)


if __name__ == "__main__":
    build()
