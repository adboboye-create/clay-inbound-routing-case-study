"""Run made-up form fills through the six routing steps, the way the Clay workflow does.

In Clay each step is a Python code node that reads its inputs with context.get_input().
Here a small stand-in context passes them in. The table lookups and the paid company
lookup are replaced by the values in the sample file. The AI label and the search by
company name are not simulated.

    python3 examples/run_example.py [examples/sample_requests.json]
"""
import importlib.util
import json
import pathlib
import sys
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent


class Context:
    def __init__(self, **inputs):
        self.inputs = inputs

    def get_input(self, key):
        return self.inputs.get(key)


def step(name, **inputs):
    spec = importlib.util.spec_from_file_location(name, ROOT / "routing" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.handler(Context(**inputs))


def route(form, received_at, table, data):
    out = step("step1_clean_form", payload=json.dumps(form), received_at=received_at)
    same_email = [r for r in table if r["Email key"] == out["email_lookup"]]
    out = step("step2_free_checks", form=out["form"], same_email_rows=same_email)
    company = {}
    if out["next"] != "stop":
        out = step("step3_settle_intent", form=out["form"])
    if out["next"] != "stop":
        out = step("step4_pick_domain", form=out["form"])

        def crm(column, value):
            return [r for r in data["crm"] if r[column] == value]

        out = step("step5_check_crm", form=out["form"], by_domain=crm("Company Domain", out["domain"]),
                   by_site=crm("Company Domain", out["site_domain"]), by_name=crm("Company Name", out["company"]))
        if out["enrich"]:  # stands in for Clay's paid company lookup
            company = {"co_" + k: v for k, v in data["companies"].get(out["domain"], {}).items()}
    out = step("step6_choose_owner", form=out["form"], owner_rows=data["owners"], **company)
    return json.loads(out["row_json"])


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else ROOT / "examples" / "sample_requests.json"
    data = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    start = datetime.now(timezone.utc)
    times = [(start + timedelta(seconds=i)).isoformat() for i in range(len(data["forms"]))]
    table = [{"Email key": f["Email"].strip().lower(), "Submission ID": f["Submission ID"],
              "Submitted At": f["Submitted At"], "Payload": json.dumps(f), "Created At": t}
             for f, t in zip(data["forms"], times)]
    rows = [route(f, t, table, data) for f, t in zip(data["forms"], times)]
    for r in rows:
        print(f"{r['Submission ID']} {r['Company']}: {r['Status']} / {r['Lane']} -> {r['Owner']}")
        print(f"  {r['Why']}")
    print("\nThe brief for", rows[0]["Submission ID"])
    print(rows[0]["Brief"])


if __name__ == "__main__":
    main()
