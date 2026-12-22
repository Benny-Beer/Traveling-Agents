"""
run.py  -  File 4 of the trip-planning agent.

What this file is:
    The front door. You give it a scenario path; it runs the agent and
    writes the two files the challenge wants, in the folder validate.py reads:
        <repo>/your_solution/outputs/trip_plan_<id>.json
        <repo>/your_solution/outputs/trace_<id>.json

    If the trip is impossible (status "infeasible"), the agent STOPS and
    asks you, the organizer, which alternative to choose. Your answer is
    added to the trace and the chosen plan is saved separately
    (trip_plan_<id>_chosen.json). The submitted trip_plan_<id>.json stays
    "infeasible" with all its alternatives, as the README requires.

Run:
    python run.py <path to scenario .json>
    python run.py <path to scenario .json> --no-ask      (don't stop for a question)

Then check it with the official validator:
    python ..\\..\\..\\instructions_and_data\\selfValidationTool\\validate.py
"""
import json
import os
import sys

from world import load_scenario
from agent import TripAgent, MODEL

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
OUT_DIR = os.path.join(REPO, "your_solution", "outputs")   # where validate.py looks

RELAX_HE = {"budget": "חריגה מהתקציב", "passport": "התעלמות מכלל הדרכון",
            "abroad_only": "יעד בארץ", "everyone_travels": "לא כולם נוסעים"}


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("  wrote", os.path.relpath(path, REPO))


def ask_human(agent, plan):
    """The trip is impossible: show the question and the alternatives, and let the organizer choose."""
    print("\n=== The trip is not possible as requested ===")
    for v in plan.get("violated_constraints", []):
        print("  -", v)
    print("\nQuestion:", plan.get("question_for_human", ""))
    alts = plan.get("alternatives", [])
    for n, alt in enumerate(alts, 1):
        relax = ", ".join(RELAX_HE.get(r, r) for r in alt.get("relaxes", []))
        who = alt.get("traveler_ids") or "כולם"
        print(f"  {n}) {alt.get('destination')} | משחרר: {relax} | עלות {alt.get('budget', {}).get('total')} | נוסעים: {who}")

    while True:
        answer = input(f"\nWhich alternative? (1-{len(alts)}, Enter = decide later): ").strip()
        if answer == "":
            return None
        if answer.isdigit() and 1 <= int(answer) <= len(alts):
            choice = int(answer)
            agent.log("organizer", "approve", f"המארגנת בחרה בחלופה {choice} ({', '.join(alts[choice - 1].get('relaxes', []))})")
            return alts[choice - 1]
        print("Please type a number from the list.")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        sys.exit("Usage: python run.py <path to scenario .json> [--no-ask]")
    ask = "--no-ask" not in sys.argv

    scenario = load_scenario(args[0])          # stops here if the scenario is broken
    sid = scenario["scenario_id"]
    print(f"Planning scenario {sid} with {MODEL} ...")

    agent = TripAgent(scenario)
    plan, trace, approved = agent.run()

    if plan is None:
        sys.exit("The agent did not submit any plan. Nothing written.")
    if not approved:
        print(f"\nWARNING: the validator did not approve the plan after {agent.round} rounds. "
              "Writing it anyway so you can see what went wrong.")

    chosen = None
    if plan.get("status") == "infeasible" and ask:
        chosen = ask_human(agent, plan)

    print()
    write_json(os.path.join(OUT_DIR, f"trip_plan_{sid}.json"), plan)
    write_json(os.path.join(OUT_DIR, f"trace_{sid}.json"), agent.trace)
    if chosen:
        write_json(os.path.join(OUT_DIR, f"trip_plan_{sid}_chosen.json"), dict(chosen, scenario_id=sid))

    print(f"\nstatus: {plan.get('status')} | approved: {approved} | rounds: {agent.round} | "
          f"tokens {agent.tokens_in:,} in / {agent.tokens_out:,} out | about ${agent.cost_usd():.3f}")


if __name__ == "__main__":
    main()
