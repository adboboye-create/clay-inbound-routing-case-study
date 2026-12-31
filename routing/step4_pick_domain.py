# Step 4: Pick the domain to look up. If we searched by company name, the site title must contain
# the name they typed. If it does not, we do not guess.
import json, re


def words(s):
    s = re.sub(r"\b(inc|llc|ltd|corp|co|gmbh)\b\.?", "", (s or "").lower())
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def handler(context):
    f = json.loads(context.get_input("form"))
    found, title = context.get_input("found_domain") or "", context.get_input("found_title") or ""
    if not f["domain"]:
        f["searched_name"] = True
        n = words(f["company"])
        host = words(found).replace(" ", "")
        if found and n and (" %s " % n) in (" %s " % words(title)) and n.split()[0] in host:
            f["domain"], f["domain_from"] = found.lower(), "a search on the company name"
    if not f["domain"]:
        f["stop"] = "company_unverified"
    return {"form": json.dumps(f), "domain": f["domain"] or "none.invalid",
            "site_domain": f["site_domain"] or f["domain"] or "none.invalid", "company": f["company"] or "none"}
