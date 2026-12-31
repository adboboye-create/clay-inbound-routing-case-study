# Step 6: Decide the owner and write the brief. Every line in the brief comes from the form, the CRM,
# the owner list or Clay's company data. Nothing is written by AI, and any reply is a draft.
import json, re
from datetime import datetime, timedelta, timezone

MIN_STAFF, SMB_MAX, MAX_STAFF = 50, 200, 500       # SMB 50-200, Mid-market 201-500, Enterprise above 500
SOFTWARE = {"software development", "technology, information and internet"}
SELLS_SOFTWARE = r"\b(platform|saas|software|paas|platform-as-a-service)\b"
REPLY_MINUTES, OPEN, CLOSE = 5, 9, 17
EAST = "CT DC DE FL GA IN KY MA MD ME MI NC NH NJ NY OH PA RI SC VA VT WV".split()
CENTRAL = "AL AR IA IL KS LA MN MO MS ND NE OK SD TN TX WI".split()
WEST = "AK AZ CA CO HI ID MT NM NV OR UT WA WY".split()
NAMES = {"alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA", "colorado": "CO",
         "connecticut": "CT", "delaware": "DE", "district of columbia": "DC", "florida": "FL", "georgia": "GA",
         "hawaii": "HI", "idaho": "ID", "illinois": "IL", "indiana": "IN", "iowa": "IA", "kansas": "KS",
         "kentucky": "KY", "louisiana": "LA", "maine": "ME", "maryland": "MD", "massachusetts": "MA", "michigan": "MI",
         "minnesota": "MN", "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
         "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY", "north carolina": "NC",
         "north dakota": "ND", "ohio": "OH", "oklahoma": "OK", "oregon": "OR", "pennsylvania": "PA",
         "rhode island": "RI", "south carolina": "SC", "south dakota": "SD", "tennessee": "TN", "texas": "TX",
         "utah": "UT", "vermont": "VT", "virginia": "VA", "washington": "WA", "west virginia": "WV",
         "wisconsin": "WI", "wyoming": "WY"}
ZONES = {"America/New_York": (-5, "ET"), "America/Chicago": (-6, "CT"), "America/Los_Angeles": (-8, "PT")}


def region_of_state(s):
    s = (s or "").strip()
    c = NAMES.get(s.lower(), s.upper())
    return "US East" if c in EAST else "US Central" if c in CENTRAL else "US West" if c in WEST else ""


def when(s):
    try:
        t = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return t if t.tzinfo else None
    except ValueError:
        return None


def local(t, tz):
    std, label = ZONES.get(tz, ZONES["America/New_York"])
    y = t.year
    mar, nov = datetime(y, 3, 8), datetime(y, 11, 1)
    start = mar + timedelta(days=(6 - mar.weekday()) % 7, hours=2 - std)
    end = nov + timedelta(days=(6 - nov.weekday()) % 7, hours=1 - std)
    u = t.astimezone(timezone.utc).replace(tzinfo=None)
    return u + timedelta(hours=std + (1 if start <= u < end else 0)), label


def reply_by(submitted, tz):
    t, label = local(submitted, tz)
    is_open = t.weekday() < 5 and OPEN <= t.hour < CLOSE
    if not is_open:
        if t.weekday() >= 5 or t.hour >= CLOSE:
            t += timedelta(days=1)
        while t.weekday() >= 5:
            t += timedelta(days=1)
        t = t.replace(hour=OPEN, minute=0, second=0, microsecond=0)
    return stamp(t + timedelta(minutes=REPLY_MINUTES), label), is_open


def stamp(t, label):
    return "%s %d %s %d, %d:%02d %s %s" % (t.strftime("%a"), t.day, t.strftime("%b"), t.year, t.hour % 12 or 12,
                                          t.minute, "AM" if t.hour < 12 else "PM", label)


def cover(owner_id, owners):
    """Follow backups until someone is active. Returns the owner and a note on why it moved."""
    seen, note, cur = set(), "", owners.get(owner_id)
    while cur and cur["Status"] != "Active" and cur["Owner ID"] not in seen:
        seen.add(cur["Owner ID"])
        nxt = owners.get(cur.get("Backup Owner ID") or "")
        why = "has left the company" if "left" in cur["Status"].lower() else "is " + cur["Status"].lower()
        note += "%s %s, so this goes to %s. " % (cur["Name"], why, "their backup, " + nxt["Name"] if nxt else "RevOps")
        cur = nxt
    return (cur if cur and cur["Status"] == "Active" else None), note.strip()


def page_words(pages):
    out = []
    for p in pages:
        l = p.lower()
        w = ("the pricing page" if "pricing" in l else "a comparison page" if "compare" in l else
             "the SOC 2 page" if "soc" in l else "the docs" if "doc" in l else p)
        if w not in out:
            out.append(w)
    return out[0] if len(out) == 1 else ", ".join(out[:-1]) + " and " + out[-1] if out else ""


def opener(message, pages):
    """A first question for the call, based only on what they asked and the pages they read."""
    p, out = " ".join(pages).lower(), []
    if re.search(r"pricing|\bprices?\b|\bquote\b", message.lower()):
        out.append("They asked about pricing, so have it ready.")
    if "compare" in p:
        out.append("They read a comparison page. Ask who else they are looking at.")
    if "soc" in p:
        out.append("They read the SOC 2 page. Ask if an audit date is driving this.")
    if not out and "pricing" in p:
        out.append("They read the pricing page. Ask about budget and timing.")
    return " ".join(out) or "There are no pages to go on. Ask what prompted the request."


def handler(context):
    f = json.loads(context.get_input("form"))
    size_hold = False
    rows = context.get_input("owner_rows")
    owners = {o.get("Owner ID"): o for o in rows if o.get("Owner ID")} if isinstance(rows, list) else {}
    g = context.get_input
    c = {k: g("co_" + k) for k in ("name", "country", "industry", "staff", "band", "hq", "about", "refreshed", "state", "about2", "sector")}
    enriched = bool(c["name"] or c["industry"])
    stop, flags = f["stop"], []
    name = " ".join(x for x in (f["first"], f["last"]) if x) or "Name not given"
    company = f["company"] or c["name"] or "Company not given"
    status, lane, owner, rule, qualified, moved, region, seg = "", "", None, "", "No", "", "", ""
    revops = "RevOps (Priya Shah) to clear"

    if stop == "empty":
        status, lane, rule = "Closed", "Empty form", "The form arrived with nothing in it."
    elif stop == "junk":
        status, lane, rule = "Closed", "Test or spam", "Reads as a test entry or a sales pitch to us, not a request."
    elif stop == "student":
        status, lane, rule = "Closed", "Not a buyer", "A student or class project, not a company buying."
    elif stop == "duplicate":
        status, lane = "Closed", "Duplicate"
        rule = "Same person already asked in %s. That request keeps the owner, so nobody contacts them twice." % f["duplicate_of"]
    elif stop == "support":
        lane, owner = "Support", owners.get("support")
        rule = "A support question. It never goes to sales."
    elif stop in ("customer", "open_deal"):
        crm = f["crm"]
        owner, moved = cover(crm["owner_id"], owners)
        if stop == "customer":
            lane = "Existing customer"
            rule = "%s is a customer in the CRM%s. Customers stay with their account manager." % (
                crm["name"], " (product: %s)" % crm["products"] if crm["products"] else "")
        else:
            lane = "Open deal"
            rule = "%s has an open deal in the CRM (stage: %s). It stays with the deal owner." % (crm["name"], crm["deal_stage"] or crm["stage"])
        if crm["matched_on"] != "domain":
            flags.append("Matched to the CRM on company name only, because they used a personal email.")
        if not owner:
            status, rule = "Hold", rule + " No active owner or backup is on the owner list."
    elif stop == "says_customer":
        status, lane = "Hold", "Check customer status"
        crm = f.get("crm") or {}
        if crm.get("stage"):
            rule = "They say they are a customer, but the CRM lists %s as a %s, not a customer. Confirm before anyone in sales replies." % (crm["name"] or company, crm["stage"])
        else:
            rule = "They say they are a customer, but %s is not in the CRM file. Confirm before anyone in sales replies." % (f["domain"] or company)
    elif stop == "possible_customer":
        status, lane = "Hold", "Check customer status"
        rule = "The CRM has a %s with this company name (%s), but the domain here is %s. Confirm it is not the same company." % (
            f["crm"]["stage"].lower(), f["crm"]["domain"], f["domain"])
    elif stop == "outside_us":
        status, lane = "Closed", "Outside the US"
        rule = "They gave %s as their country. Vantis sells to US companies and no rep covers it. No credits spent." % f["country"]
    elif stop == "no_company":
        status, lane, rule = "Hold", "Missing details", "No company name or website, and no work email, so there is nothing to check or route on."
    elif stop == "no_ask":
        status, lane, rule = "Hold", "Missing details", "No clear request and no buying pages read, so we do not know what they want."
    elif stop == "company_unverified":
        status, lane, rule = "Hold", "Confirm company", "Personal email, and a search on the company name did not give a clear match."
    elif not enriched:
        status, lane, rule = "Hold", "Confirm company", "Clay has no company record for %s, so size and industry are not known." % f["domain"]
    else:
        staff = int(float(c["staff"])) if c["staff"] not in (None, "") else None
        ind = (c["industry"] or "").strip()
        software = ind.lower() in SOFTWARE
        sector = " ".join(c["sector"]) if isinstance(c["sector"], list) else str(c["sector"] or "")
        maybe_software = "software" in sector.lower()
        if not software and re.search(SELLS_SOFTWARE, ("%s %s" % (c["about"] or "", c["about2"] or "")).lower()):
            software = True
            flags.append("Clay lists the industry as %s. Counted as software because its company description says it sells a software product or platform." % (ind or "unknown"))
        nums = [int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*", c["band"] or "")]
        if staff is None and nums:
            staff = nums[0]
            flags.append("No exact headcount, so the size band (%s) was used." % c["band"])
        elif staff is not None and len(nums) == 2 and not nums[0] <= staff <= nums[1]:
            flags.append("Clay counts %s people, but the size band says %s. The count was used. Ask how big they are, because size decides which team owns this." % (format(staff, ","), c["band"]))
        region = f["region"] if f["region"] in ("US East", "US Central", "US West") else ""
        src = "their location"
        if not region:
            region = region_of_state(f["state"])
        if not region:
            region, src = region_of_state(c["state"]), "company HQ, because the form had no location"
            if region:
                flags.append("No location on the form. Region comes from the company HQ (%s)." % c["hq"])
        if (c["country"] or "").upper() not in ("US", "USA", "UNITED STATES"):
            status, lane, rule = "Closed", "Not a fit", "Clay shows the company is based in %s, not the US." % (c["country"] or "an unknown country")
        elif not software and maybe_software:
            status, lane, rule = "Hold", "Confirm company", "Clay's data disagrees on whether this is a software company (industry: %s, sector: %s)." % (ind or "unknown", sector)
        elif not software:
            status, lane, rule = "Closed", "Not a fit", "Clay lists the industry as %s, not software." % (ind or "unknown")
        elif staff is None:
            status, lane, rule = "Hold", "Confirm company", "Clay has no headcount for this company."
        elif staff < MIN_STAFF and len(nums) == 2 and nums[1] >= MIN_STAFF and not nums[0] <= staff <= nums[1]:
            status, lane, size_hold = "Hold", "Confirm company", True
            flags = [x for x in flags if not x.startswith("Clay counts ")]
            rule = "Clay's data disagrees on size: it counts %d people, under the %d minimum, but its size band says %s. Confirm before closing it." % (staff, MIN_STAFF, c["band"])
        elif staff < MIN_STAFF:
            status, lane, rule = "Closed", "Not a fit", "%d employees, under the %d minimum." % (staff, MIN_STAFF)
        elif not region:
            status, lane, rule = "Hold", "Confirm region", "A fit, but there is no US region on the form or for the HQ."
        else:
            seg = "Enterprise" if staff > MAX_STAFF else "SMB" if staff <= SMB_MAX else "Mid-market"
            if seg == "Enterprise":
                lane = "Enterprise (above target size)"
                tz = "America/Los_Angeles" if region == "US West" else "America/New_York"
                team = [o for o in owners.values() if o["Team"] == "Enterprise"]
                match = [o for o in team if o["Timezone"] == tz] or team
                rule = "%s employees is above Vantis's 50 to 500 target, so it does not count as qualified. The Enterprise team covers this size." % format(staff, ",")
            else:
                lane, qualified = "New business", "Yes"
                match = [o for o in owners.values() if o["Team"] == "New business" and o["Region"] == region and o["Segment"] in (seg, "Any")]
                rule = "US software company with %d employees: %s, %s (from %s)." % (staff, seg, region, src)
            if match:
                owner, moved = cover(match[0]["Owner ID"], owners)
            if not owner:
                status, rule = "Hold", rule + " No active rep covers this patch."
    if owner:
        status = "Routed"

    if f.get("override_attempt"):
        flags.append("The message tries to change where it is routed. It was treated as text and ignored.")
    if status != "Closed":
        if f["email_typed"] and not f["email"]:
            flags.append("The email they typed is not valid (%s). Check it before you reply." % f["email_typed"])
        if not f["email_typed"]:
            flags.append("No email on the form.")
        if f["personal_email"] and stop != "support":
            flags.append("Personal email. The company is what they typed, and we have not confirmed they work there.")
        if f["domains_differ"]:
            flags.append("Their email domain and the website they gave are different (%s, %s)." % (f["domain"], f["site_domain"]))
        t = f["title"].lower()
        if lane in ("New business", "Enterprise (above target size)") and not (
                re.search(r"\b(ciso|cso)\b", t) or ("security" in t and re.search(r"head|vp|vice|director|chief|lead", t))):
            flags.append("%s is not a security leader's title. Ask who owns penetration testing." % (f["title"] or "No title given, so this"))
        if f.get("no_clear_ask"):
            flags.append("They did not ask for a demo in the message. The pages they read are the buying signal.")
        crm = f.get("crm") or {}
        if crm.get("stage") == "Lead" and stop != "says_customer":
            flags.append("Already in the CRM as a lead with no owner.")

    submitted = when(f["submitted_at"])
    due, in_hours = ("", None)
    if owner and submitted:
        due, in_hours = reply_by(submitted, owner["Timezone"])
    asked = "“%s”" % f["message"] if f["message"] else "No message."
    pages = page_words(f["pages"])
    visits = f["visits"] if f["visits"].isdigit() else ""
    hot = status == "Routed" and qualified == "Yes" and bool(re.search("pricing|compare|soc", " ".join(f["pages"]).lower()))

    brief = ""
    if status in ("Routed", "Hold"):
        b = ["WHO: %s%s, %s%s" % (name, ", " + f["title"] if f["title"] else "", company, " (%s)" % f["domain"] if f["domain"] else "")]
        sent = stamp(*local(submitted, owner["Timezone"] if owner else "America/New_York")) if submitted else "time not given"
        b.append("ASKED: %s Sent %s." % (asked, sent))
        if enriched and lane != "Support":
            b.append("COMPANY: %s employees, %s, HQ %s, %s. Source: Clay%s." % (
                format(int(float(c["staff"])), ",") if c["staff"] not in (None, "") else "Unknown number of", c["industry"] or "industry unknown",
                c["hq"] or "unknown", c["country"] or "country unknown", ", updated " + str(c["refreshed"])[:10] if c["refreshed"] else ""))
        if lane != "Support":
            why = "Read %s before the form." % pages if pages else "No pages recorded before the form."
            if visits and visits != "0":
                why += " %s site visit%s in the 14 days before." % (visits, "" if visits == "1" else "s")
            b.append("WHY NOW: " + why)
        b.append(("WHY YOU: " if owner else "WHY IT IS HELD: ") + rule + (" " + moved if moved else ""))
        if flags:
            b.append("CHECK FIRST: " + " ".join(flags))
        if owner and lane in ("New business", "Enterprise (above target size)"):
            b.append("OPEN WITH: " + opener(f["message"], f["pages"]))
        if owner:
            b.append("NEXT: Reply by %s.%s" % (due or "the end of the next 5 working minutes",
                     "" if in_hours in (True, None) else " It came in outside your hours, so the clock starts when you open."))
        else:
            todo = {"Check customer status": "RevOps checks the account, then sends it to the account manager or back to routing.",
                    "Confirm company": "RevOps confirms the company, then routes it.",
                    "Missing details": "RevOps finds the person or closes it." if not f["email"] else "RevOps sends the draft to get the missing details."}
            b.append("NEXT: " + todo.get(lane, "RevOps assigns an owner."))
        brief = "\n".join(b)

    draft = ""
    if status in ("Routed", "Hold") and f["email"]:
        hi = "Hi %s,\n\n" % (f["first"] or "there")
        by = "\n\n%s" % (owner["Name"] if owner else "The Vantis team")
        q = f["message"]
        quoted = " You asked: “%s”" % q if q.endswith("?") else ""
        if lane == "Support":
            body = "Thanks for telling us. You wrote: “%s” The support team has this now. When did it start, and is it affecting everyone or only you?" % q
            by = "\n\nVantis support"
        elif lane == "Existing customer":
            body = "Thanks for getting in touch.%s I look after your account, so I'll pick this up myself. When suits you for a short call this week?" % quoted
            if moved:
                body = "Thanks for getting in touch.%s I'm covering your account, so I'll pick this up. When suits you for a short call this week?" % quoted
        elif lane == "Open deal":
            body = "Thanks for your note. I'm already working with your team at %s, so I'll pick this up. When suits you for a short call this week?" % company
            if moved:
                body = "Thanks for your note. I'm covering for a colleague on %s, so I'll pick this up. When suits you for a short call this week?" % company
        elif lane == "Check customer status":
            body = "Thanks for getting in touch. I want to get you to the right person first. Which email or company name is your Vantis account under?"
        elif size_hold:
            body = "Thanks for getting in touch with Vantis.%s So I can get you to the right person, roughly how many people work at %s?" % (quoted, company)
        elif lane in ("Confirm company", "Missing details", "Confirm region") and not owner:
            need = []
            if f["personal_email"]:
                need.append("your work email")
            if not f["domain"]:
                need.append("your company website")
            if stop == "no_ask":
                need.append("what you'd like help with")
            if not need:
                need.append("a line on what %s does" % company)
            body = "Thanks for getting in touch with Vantis.%s So I can get you to the right person, could you reply with %s?" % (quoted, " and ".join([", ".join(need[:-1]), need[-1]] if len(need) > 1 else need))
        else:
            body = "Thanks for getting in touch with Vantis.%s What are you hoping to get tested, and is there a date you're working towards? If it's easier to talk, send me two times that suit you this week." % quoted
            if f["personal_email"]:
                body += " Could you also reply from your work email so I can set things up for %s?" % company
        draft = hi + body + by

    received = when(f["received_at"])
    now = datetime.now(timezone.utc)
    secs = round((now - received).total_seconds()) if received else ""
    row = {
        "Submission ID": f["id"] or "(none)", "Status": status, "Lane": lane, "Owner": owner["Name"] if owner else (revops if status == "Hold" else "No owner needed"),
        "Owner ID": owner["Owner ID"] if owner else "", "Qualified": qualified, "Priority": "Hot" if hot else "Normal" if owner else "",
        "Why": (rule + (" " + moved if moved else "")).strip(), "Brief": brief, "Draft reply (not sent)": draft,
        "Reply by": due, "Seconds to route": secs, "Name": name, "Title": f["title"], "Email": f["email"] or f["email_typed"],
        "Company": company, "Domain": f["domain"], "Employees": c["staff"] if c["staff"] not in (None, "") else "",
        "Industry": c["industry"] or "", "Segment": seg, "Region": region, "Message": f["message"], "Duplicate of": f["duplicate_of"] if stop == "duplicate" else "",
        "Checks for the owner": " ".join(flags), "Submitted at": f["submitted_at"], "Received at": f["received_at"],
        "Company lookups (credits)": (1 if f.get("searched_name") else 0) + (1 if not stop else 0), "AI label used": "Yes" if f.get("ai_used") else "No",
    }
    return {"row_json": json.dumps(row), "status": status, "lane": lane, "owner": row["Owner"]}
