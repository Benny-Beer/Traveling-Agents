"""
run.py  -  run the whole team on one scenario.

    python run.py s3            search, choose, explain and check
    python run.py s3 --saved    skip the search, use the one saved in the last run (cheaper, for tests)
    python run.py s3 --resume   continue a search that stopped in the middle
"""
import json
import os
import sys

from progress import Progress
from run_log import Trace
from search import SCENARIOS, search
from alternatives import find_alternatives
from repair import check_and_repair, ending
from travel_agent import HERE
from base_agent import TOKENS
from world import load_json, load_scenario

SAVED = os.path.join(HERE, "saved")                   # the search for --saved, and the texts of every round
OUTPUTS = os.path.join(HERE, "..", "..", "outputs")   # what we submit. validate.py reads it


def save(folder, name, data):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"  wrote {os.path.basename(folder)}/{name}")


def print_tokens():
    """How many tokens each agent used in this run."""
    print("\nTOKENS:")
    for name, (tokens_in, tokens_out) in TOKENS.items():
        print(f"  {name:<11}{tokens_in:>9,} in {tokens_out:>8,} out")
    print(f"  {'total':<11}{sum(t[0] for t in TOKENS.values()):>9,} in {sum(t[1] for t in TOKENS.values()):>8,} out")


def full_search(sid, scenario, trace, resume):
    """The search, and the alternatives if nothing is possible. Every finished answer is saved on the way."""
    progress = Progress(os.path.join(SAVED, f"progress_{sid}.json"), resume)
    try:
        found = search(scenario, trace, progress=progress)
        if not found["plans"]:
            found.update(find_alternatives(scenario, found, trace, progress=progress))
    except (Exception, KeyboardInterrupt):
        print(f"\nThe search stopped in the middle. To continue from here: python run.py {sid} --resume\n")
        raise
    found = {**found, "unproven": sorted(found["unproven"]), "trace": list(trace.lines)}
    save(SAVED, f"search_{sid}.json", found)
    progress.clear()
    return found


def main():
    args = [a for a in sys.argv[1:] if a not in ("--saved", "--resume")]
    if len(args) != 1:
        sys.exit("Usage: python run.py <s1|s2|s3|s4> [--saved | --resume]")
    sid = args[0]
    scenario = load_scenario(os.path.join(SCENARIOS, f"{sid}.json"))
    trace = Trace()

    if "--saved" in sys.argv:
        found = load_json(os.path.join(SAVED, f"search_{sid}.json"))
        trace.lines = found["trace"]
    else:
        found = full_search(sid, scenario, trace, "--resume" in sys.argv)
    if not found["plans"] and len(found["alternatives"]) < 2:
        sys.exit("Less than 2 alternatives, an agent made a mistake twice. Run again.")

    plan, problems = check_and_repair(scenario, found, trace)
    save(OUTPUTS, f"trip_plan_{sid}.json", plan)
    save(OUTPUTS, f"trace_{sid}.json", trace.lines)
    save(SAVED, f"rounds_{sid}.json", trace.rounds)
    print(json.dumps(plan["tradeoffs"], ensure_ascii=False, indent=2))
    print("\nQUESTION:", plan.get("question_for_human", "none, the trip is possible"))
    print(f"NOT APPROVED. {ending(plan, problems)}:" if problems else "APPROVED by the checker")
    for problem in problems:
        number = f"הסבר {problem['explanation']}: " if problem["explanation"] else ""
        print(f"  x {number}{problem['what_is_wrong']}\n      המשפט: {problem['quote']}")
    print_tokens()


if __name__ == "__main__":
    main()
