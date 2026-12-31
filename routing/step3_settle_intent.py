# Step 3: Settle what they want. Uses the AI label only when the plain rules could not tell.
import json, re

BUYING = r"pricing|compare|soc2|soc-2|demo"


def handler(context):
    f = json.loads(context.get_input("form"))
    label = context.get_input("ai_label") or ""
    unsure = context.get_input("ai_unsure")
    if not f["stop"] and f["intent"] == "unclear":
        f["ai_used"] = True
        if label and unsure is not True:
            f["intent"] = {"buying": "sales", "support": "support", "junk": "junk", "student": "student"}.get(label, "unclear")
        if f["intent"] in ("support", "junk", "student"):
            f["stop"] = f["intent"]
    if not f["stop"] and f["intent"] in ("blank", "unclear"):
        # No clear ask. Buying pages before the form are enough to treat it as a sales enquiry.
        if re.search(BUYING, " ".join(f["pages"]).lower()):
            f["no_clear_ask"], f["intent"] = True, "sales"
        else:
            f["stop"] = "no_ask"
    nxt = "stop" if f["stop"] else ("find_domain" if not f["domain"] else "crm")
    return {"form": json.dumps(f), "next": nxt, "company": f["company"] or "unknown"}
