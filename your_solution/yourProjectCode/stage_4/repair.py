"""
repair.py  -  the repair loop of the travel agent (main). Plain Python, no AI here.

    main chooses a plan and explains it
    up to 3 rounds:
        the checker checks
        no must_fix?  approve, finished
        must_fix?     veto, and whoever is responsible fixes it:
                          the plan breaks a rule    other activities, or another plan
                          an explanation is wrong   main writes only that one again
    3 vetoes?         escalate: Noa decides
After a wrong explanation, the checker reads only what was written again. After
a new plan it reads everything.
No plan is possible? The same loop, for the explanations of the alternatives.
At the end always escalate, because Noa has to choose.
"""
from search import run_checked
from constants import MAX_ROUNDS, ORGANIZER_HEBREW
from travel_agent import TravelAgent
from advice_agent import AdviceAgent
from activities_agent import ActivitiesAgent
from checker_agent import CheckerAgent
from facts import explanations


def explain(main, trace):
    """The travel agent writes all the explanations (and first chooses a plan, if none is chosen)."""
    plan = main.run()
    trace.add("main", "propose", main.summary(plan))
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


def broken_rules(problems):
    """The problems of the plan itself. Only validate.py decides that. The others are in the explanations."""
    return [p for p in problems if p["found_by"] == "code" and p["source"] == "validate.py"]


def fix(main, plan, problems, trace, options):
    """Send the problems to whoever has to fix them. Returns the new plan (None if there is no plan left),
    and the numbers of the explanations that the checker has to read (None = all)."""
    broken = broken_rules(problems)
    if not broken:
        numbers = sorted({p["explanation"] for p in problems if p["type"] == "must_fix"})
        names = ", ".join(str(n) for n in numbers)
        trace.add("main", "revise", f"לתיקון אצל: main, הסברים: {names}")
        plan = main.rewrite(plan, problems)
        trace.add("main", "propose", f"נכתבו מחדש הסברים: {names}. השאר לא השתנו")
        return plan, numbers
    fixers = {p["fix_by"] for p in broken}
    trace.add("main", "revise", f"לתיקון אצל: {', '.join(sorted(fixers))}")
    if plan["status"] == "infeasible":  # the alternatives are already checked, only the texts can change
        return explain(main, trace), None
    if fixers != {"activities"} or not fix_activities(main, broken, trace, options):
        main.drop_plan()
    return (explain(main, trace) if main.parts else None), None


def ending(plan, problems):
    """What is not approved in the end: the trip itself, or only a text about it."""
    if broken_rules(problems):
        return "הטיול לא תקין, הוא שובר חוק"
    trip = "הטיול תקין" if plan["status"] == "feasible" else "החלופות תקינות"
    return f"{trip}. הסברים שלא אושרו: {len({p['explanation'] for p in problems})}"


def check_and_repair(scenario, found, trace, **options):
    """The whole loop. Returns the last plan, and the problems that are left (none = approved)."""
    main = (TravelAgent if found["plans"] else AdviceAgent)(scenario, found, **options)
    plan, to_read = explain(main, trace), None
    for trace.round in range(1, MAX_ROUNDS + 1):
        verdict = CheckerAgent(scenario, plan, found["answers"], only=to_read, **options).run({"scenario": scenario})
        problems = verdict["problems"]
        trace.rounds.append({"round": trace.round, "claude_read": to_read or "all",
                             "explanations": explanations(plan), "problems": problems})
        if verdict["approved"]:
            trace.add("checker", "approve", f"אין טעויות חובה, {len(problems)} הערות איכות")
            if plan["status"] == "infeasible":
                trace.add("main", "escalate", plan["question_for_human"])
            return plan, []
        must_fix = [p for p in problems if p["type"] == "must_fix"]
        trace.add("checker", "veto", f"{len(must_fix)} טעויות חובה: " + " | ".join(p["what_is_wrong"] for p in must_fix))
        if trace.round < MAX_ROUNDS:
            new_plan, to_read = fix(main, plan, problems, trace, options)
            if not new_plan:
                break
            plan = new_plan
    trace.add("main", "escalate", f"לא נפתר אחרי {trace.round} סבבים. {ending(plan, must_fix)}. ההחלטה אצל {ORGANIZER_HEBREW}")
    return plan, must_fix
