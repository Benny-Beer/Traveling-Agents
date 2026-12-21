"""
checker.py  -  File 2 of the trip-planning agent.

What this file is:
    The agent's "conscience". It wraps your validate.py (unchanged) so the
    agent can check a draft plan BEFORE it writes it out. In File 3 the
    function check_plan() becomes a tool: Claude proposes a plan, calls
    check_plan, reads the errors, and fixes them (up to 3 rounds).

Why reuse validate.py: it is the same checker the graders run, so if our
tool says "ok", the real check will say "ok" too. We also use its
computed budget total, so the agent never has to do the math itself.

No AI here either. Plain Python.

Test it on its own:
    python checker.py <scenario .json> <plan .json>
    e.g. python checker.py example_scenario.json example_trip_plan.json
"""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# This file lives in   <repo>/your_solution/yourProjectCode/Stage_1/
# validate.py lives in <repo>/instructions_and_data/selfValidationTool/
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
VALIDATOR_DIR = os.path.join(REPO, "instructions_and_data", "selfValidationTool")
DEFAULT_DATA_DIR = os.path.join(REPO, "instructions_and_data", "data")

# Python only imports from folders on sys.path, so we add the validator's folder.
sys.path.insert(0, VALIDATOR_DIR)
import validate  # noqa: E402  (your file, used as-is, not copied or changed)

_world = None


def get_world(data_dir=DEFAULT_DATA_DIR):
    """validate.py has its own World class (dicts by id). Load it once."""
    global _world
    if _world is None:
        _world = validate.World(data_dir)
    return _world


def check_plan(scenario, plan):
    """
    Check one full plan (feasible, or an infeasible one with alternatives).
    Returns a dict the model can read:
        ok        - True if there are no hard-constraint errors
        errors    - list of broken hard constraints (must fix)
        warnings  - unmet wishes (explain them in tradeoffs)
        computed  - the real total and per-category / per-traveler cost
    """
    plan = copy.deepcopy(plan)  # validate.py writes _computed into the plan
    errors, warnings = validate.check_trip_plan(get_world(), scenario, plan)
    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "computed": plan.get("_computed"),
    }


def price_plan(scenario, plan, relaxes=None):
    """
    Just the cost, so the agent can fill in budget.total correctly.
    relaxes: e.g. ["budget"] when pricing an alternative.
    """
    plan = copy.deepcopy(plan)
    plan["_relax"] = relaxes or plan.get("relaxes", [])
    plan.setdefault("budget", {"total": 0})
    validate.compute(get_world(), scenario, plan, [])
    return plan.get("_computed")


def check_trace(trace, scenario, status):
    """Check the run log (needs 2+ agent names, valid actions, rounds <= 3)."""
    errors, warnings = validate.check_trace(trace, scenario, status)
    return {"ok": not errors, "errors": errors, "warnings": warnings}



if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: python checker.py <scenario .json> <plan .json>")
    scn_path, plan_path = sys.argv[1], sys.argv[2]
    scn = validate.load(scn_path)
    plan = validate.load(plan_path)

    print("1) The plan as given:")
    r = check_plan(scn, plan)
    print("   ok:", r["ok"], "| total:", r["computed"]["total"], "| errors:", r["errors"], "| warnings:", r["warnings"])

    print("\n2) Same plan, but we break it on purpose (Dana goes to the 40-step observatory):")
    broken = copy.deepcopy(plan)
    broken["days"][1]["items"].append(
        {"activity_id": "A-ETH-03", "start": "15:00", "end": "17:00", "traveler_ids": ["dana"]})
    r = check_plan(scn, broken)
    print("   ok:", r["ok"])
    for e in r["errors"]:
        print("   x", e)
    print("   real total now:", price_plan(scn, broken)["total"], "(the agent copies this into budget.total)")
