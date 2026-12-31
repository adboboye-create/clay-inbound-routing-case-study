# Step 5: Is this a customer or an open deal? If so it stays with the rep who has it, at no cost.
# Only a new US request goes on to paid enrichment.
import json

US = {"united states", "us", "usa", "u.s.", "u.s.a.", "united states of america", "america"}


def first(rows):
    return rows[0] if isinstance(rows, list) and rows else None


def handler(context):
    f = json.loads(context.get_input("form"))
    by_domain = first(context.get_input("by_domain")) or first(context.get_input("by_site"))
    by_name = first(context.get_input("by_name"))
    a = by_domain or by_name
    if a and not f["stop"] or (a and f["stop"] == "company_unverified"):
        stage = (a.get("Lifecycle Stage") or "").strip()
        f["crm"] = {"name": a.get("Company Name") or "", "domain": a.get("Company Domain") or "", "stage": stage,
                    "owner_id": a.get("Account Owner ID") or "", "deal_stage": a.get("Open Deal Stage") or "",
                    "products": a.get("Products") or "", "matched_on": "domain" if by_domain else "company name"}
        held = stage == "Customer" or stage == "Opportunity" or bool(f["crm"]["deal_stage"])
        if held and not by_domain and not f["personal_email"]:
            f["stop"] = "possible_customer"      # same name, different domain: a person should look
        elif stage == "Customer":
            f["stop"] = "customer"
        elif held:
            f["stop"] = "open_deal"
    if not f["stop"] and f["says_customer"]:
        f["stop"] = "says_customer"
    if not f["stop"] and f["country"] and f["country"].lower() not in US:
        f["stop"] = "outside_us"
    return {"form": json.dumps(f), "enrich": not f["stop"], "domain": f["domain"] or "none.invalid"}
