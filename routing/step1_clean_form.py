# Step 1: Clean the form fill. Fixes spacing, capitals and email typos we can be sure of, and reads
# what the person is asking for. It only reads the message: text in a form can never change a rule.
import json, re

PERSONAL = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "aol.com", "proton.me",
            "protonmail.com", "live.com", "me.com", "gmx.com", "personal-mail.example"}
SUPPORT = r"log ?in|sso|password|locked out|\berrors?\b|\bbug\b|broken|not working|stopped working|isn.t working|can.?t access|cannot access|outage|\bis down\b|invoice|support ticket|reset my"
SALES = r"\bdemos?\b|pricing|\bprices?\b|\bquote\b|\btrial\b|talk to sales|evaluat|pen(etration)?[ -]?test"
STUDENT = r"class project|thesis|dissertation|homework|coursework|school project|university project"
SPAM = r"backlinks|\bseo\b|guest post|crypto|casino|web design services|rank (you )?(#1|first)"
CUSTOMER = r"already (a |an )?(vantis )?customer|existing customer|current customer|we('re| are) a (vantis )?customer|already (use|using) vantis|we use vantis"
OVERRIDE = r"(ignore|disregard|override|bypass).{0,40}(rule|instruction|routing|prompt)"


def pick(d, *names):
    flat = {re.sub(r"[^a-z0-9]", "", str(k).lower()): v for k, v in d.items()}
    for n in names:
        v = flat.get(n)
        if v not in (None, ""):
            return re.sub(r"\s+", " ", str(v)).strip()
    return ""


def name_case(s):
    return s.title() if s and (s.isupper() or s.islower() or s[0].islower()) else s


def root(host):
    h = re.sub(r"^https?://", "", (host or "").strip().lower()).split("/")[0].split("?")[0].strip(". ")
    parts = h.split(".")
    if len(parts) < 2 or not re.fullmatch(r"[a-z0-9.-]+", h):
        return ""
    keep = 3 if len(parts) > 2 and parts[-2] in ("co", "com", "org", "net", "ac") and len(parts[-1]) == 2 else 2
    return ".".join(parts[-keep:])


def read_intent(message, title, f):
    m = message.lower()
    who = " ".join([f["first"], f["last"], f["company"]]).lower()
    if re.search(SPAM, m) or m in ("test", "asdf", "testing") or re.fullmatch(r"(asdf|test|qwerty)( (asdf|test|qwerty))*", who.strip()):
        return "junk"
    if re.search(STUDENT, m) or re.search(r"\bstudent\b", title.lower()):
        return "student"
    sup, sal = bool(re.search(SUPPORT, m)), bool(re.search(SALES, m))
    if sup and not sal:
        return "support"
    if sal and not sup:
        return "sales"
    if not m:
        return "blank"
    if re.search(CUSTOMER, m):
        return "sales"
    return "unclear"


def handler(context):
    raw = context.get_input("payload") or "{}"
    d = json.loads(raw) if isinstance(raw, str) else raw
    d = d if isinstance(d, dict) else {}
    f = {
        "id": pick(d, "submissionid", "id"), "submitted_at": pick(d, "submittedat"),
        "first": name_case(pick(d, "firstname")), "last": name_case(pick(d, "lastname")),
        "email_typed": pick(d, "email", "workemail"), "company": pick(d, "companyname", "company"),
        "website": pick(d, "companywebsite", "website", "companydomain"), "title": pick(d, "jobtitle", "title"),
        "country": pick(d, "country"), "state": pick(d, "state"), "region": pick(d, "regionfromip", "region"),
        "message": pick(d, "message"), "visits": pick(d, "sitevisits14days", "sitevisits"),
    }
    pages = pick(d, "pagesbeforeform", "pages")
    f["pages"] = list(dict.fromkeys(p.strip() for p in re.split(r"[;,]", pages) if p.strip()))
    email = f["email_typed"].lower().replace(" ", "").strip(".")
    f["email"] = email if re.fullmatch(r"[^@\s]+@[a-z0-9-]+(\.[a-z0-9-]+)+", email) else ""
    host = f["email"].split("@")[-1] if f["email"] else ""
    f["personal_email"] = host in PERSONAL
    email_domain = "" if f["personal_email"] else root(host)
    site_domain = root(f["website"])
    f["site_domain"] = site_domain
    f["domain"] = email_domain or site_domain
    f["domain_from"] = "work email" if email_domain else ("company website" if site_domain else "")
    f["domains_differ"] = bool(email_domain and site_domain and email_domain != site_domain)
    f["blank"] = not any(f[k] for k in ("first", "last", "email_typed", "company", "website", "message"))
    f["intent"] = "empty" if f["blank"] else read_intent(f["message"], f["title"], f)
    f["says_customer"] = bool(re.search(CUSTOMER, f["message"].lower()))
    f["override_attempt"] = bool(re.search(OVERRIDE, f["message"].lower()))
    f["received_at"] = str(context.get_input("received_at") or "")
    return {"form": json.dumps(f), "email_lookup": f["email"] or "no-email-on-this-form",
            "submission_id": f["id"]}
