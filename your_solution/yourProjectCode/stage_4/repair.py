"""
repair.py  -  the repair loop of the travel agent (main). Plain Python, no AI here.

    main chooses a plan and explains it
    up to 3 rounds:
        the checker checks
        no must_fix?  approve, finished
        must_fix?     veto, and whoever is responsible fixes it
    3 vetoes?         escalate: Noa decides
"""
from search import run_checked
from travel_agent import TravelAgent
from activities_agent import ActivitiesAgent
from checker_agent import CheckerAgent

MAX_ROUNDS = 3


def explain(main, trace, task=None):
    """The travel agent writes the explanations (and first chooses a plan, if none is chosen)."""
    plan = main.run(task)
    trace.add("main", "propose", f"{main.chosen}, {plan['budget']['total']} ILS, {len(plan['tradeoffs'])} הסברים")
    return plan


def fix_activities(main, problems, trace, options):
    """The activities agent repairs the days of the chosen plan. Returns False if it couldn't."""
    parts = main.parts[main.chosen]
    agent = ActivitiesAgent(main.scenario, [parts["transport"]], [parts["hotel"]], **options)
    answer, _ = run_checked(agent, {"scenario": main.scenario, "transport_combos": [parts["transport"]],
                                    "hotel_options": [parts["hotel"]], "previous_days": parts["activities"]["days"],
                                    "fix_these_problems": problems}, trace)
    if answer["valid"]:
        main.replace_activities(answer["valid"][0])
    return bool(answer["valid"])


def fix(main, plan, problems, trace, options):
    """Send the problems to whoever has to fix them. Returns the new plan, or None if there is no plan left."""
    fixers = {p["fix_by"] for p in problems if p["type"] == "must_fix"}
    trace.add("main", "revise", f"לתיקון אצל: {', '.join(sorted(fixers))}")
    if fixers == {"main"}:  # only the explanations are wrong
        return explain(main, trace, {"previous_explanations": plan["tradeoffs"], "fix_these_problems": problems})
    if fixers & {"transport", "hotels"} or not fix_activities(main, problems, trace, options):
        main.drop_plan()
    return explain(main, trace) if main.parts else None


def check_and_repair(scenario, found, trace, **options):
    """The whole loop. Returns the last plan, and the problems that are left (none = approved)."""
    main = TravelAgent(scenario, found, **options)
    plan = explain(main, trace)
    for trace.round in range(1, MAX_ROUNDS + 1):
        verdict = CheckerAgent(scenario, plan, found["answers"], **options).run({"scenario": scenario, "plan": plan})
        problems = verdict["problems"]
        if verdict["approved"]:
            trace.add("checker", "approve", f"אין טעויות חובה, {len(problems)} הערות איכות")
            return plan, []
        must_fix = [p for p in problems if p["type"] == "must_fix"]
        trace.add("checker", "veto", f"{len(must_fix)} טעויות חובה: " + " | ".join(p["what_is_wrong"] for p in must_fix))
        if trace.round < MAX_ROUNDS:
            new_plan = fix(main, plan, problems, trace, options)
            if not new_plan:
                break
            plan = new_plan
    trace.add("main", "escalate", f"לא נפתר אחרי {trace.round} סבבים, נועה מחליטה")
    return plan, must_fix
