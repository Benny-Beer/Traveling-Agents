"""
alternatives.py  -  when no plan is possible: one full alternative for each destination.

    code               picks a transport combo and a hotel for each destination
    hotels agent       rooms and explanations
    activities agent   the days
Every alternative breaks something ("relaxes"), and Noa decides what to give up.
Plain Python, no AI here.
"""
from search import run_checked, time_there
from hotels_agent import HotelsAgent, price_hotels
from activities_agent import ActivitiesAgent
from trip_plan import build_plan
from checker import price_plan
from world import World

MAX_FIXES = 2  # how many times the activities agent may fix activities that cost too much
LABELS = {"budget": "חריגה מהתקציב", "passport": "דרכון שלא בתוקף מספיק זמן", "abroad_only": 'היעד לא בחו"ל'}


def best_pair(scenario, world, city, combos):
    """The transport and the hotel that break the fewest rules in this destination."""
    wants_quiet = any("שקט" in t["wishes"] for t in scenario["travelers"])
    pairs = [(combo, hotel) for combo in combos if combo["destination"] == city
             for hotel in price_hotels(scenario, world, combo)]

    def rank(pair):  # over budget: the cheapest. Otherwise like in the search: quiet, time there, price
        combo, hotel = pair
        broken = [b["relaxes"] for b in hotel["broken"]]
        if "budget" in broken:
            return len(broken), 1, hotel["cost_so_far"]
        return (len(broken), 0, wants_quiet and not hotel["quiet"], -time_there(scenario, world, combo),
                hotel["cost_so_far"])

    return min(pairs, key=rank, default=None)


def over_budget(balance):
    """Who has no money left: {"group": -260, "ran": -440}"""
    left = {"group": balance["group_left"], **balance["personal_left"]}
    return {who: money for who, money in left.items() if money < 0}


def broken_by_activities(activities, hotels):
    """Budgets that were fine after the hotel, and are broken after the activities."""
    problems = []
    for option in activities:
        before, after = over_budget(hotels[option["combo_id"]]), over_budget(option)
        problems += [f"{option['combo_id']}: because of the activities, {who} is {-after[who]} ILS over budget. "
                     f"Remove or replace paid activities" for who in after if who not in before]
    return problems


def violated_constraints(scenario, world, alternatives, hotels):
    """What each destination breaks, in Hebrew. The code writes it, so it is always true."""
    lines = []
    for plan in alternatives:
        line = (f"{world.destination_rules(plan['destination'])['name']}: "
                f"{', '.join(LABELS[name] for name in plan['relaxes'])}")
        limit, total = scenario["group_budget_ils"], plan["budget"]["total"]
        cheapest = hotels[plan["combo_id"]]["cost_so_far"]  # without activities
        if cheapest > limit:
            line += f'. נסיעות ומלון עולים לפחות {cheapest:,} ש"ח, והתקציב הוא {limit:,} ש"ח'
        elif total > limit:
            line += f'. התוכנית המלאה עולה {total:,} ש"ח, והתקציב הוא {limit:,} ש"ח'
        lines.append(line)
    return lines


def find_alternatives(scenario, found, trace, client=None):
    """Returns {"violated_constraints": [...], "alternatives": [full plans]}. Also adds the answers to 'found'."""
    world = World()
    options = {"world": world, "client": client, "verbose": False}
    answers = found["answers"]
    combos = answers["transport"]["valid"] + answers["transport"]["over_limit"]
    pairs = [pair for city in scenario["destinations_allowed"]
             if (pair := best_pair(scenario, world, city, combos))]
    transport = {combo["combo_id"]: combo for combo, _ in pairs}
    chosen = [hotel["combo_id"] for _, hotel in pairs]

    def ask(agent, task):
        """Run an agent and replace its older answers about the same ids."""
        answer, _ = run_checked(agent, {"scenario": scenario, **task}, trace)
        new = [o["combo_id"] for o in answer["valid"] + answer["over_limit"]]
        for kind in ("valid", "over_limit"):
            old = [o for o in answers[agent.name][kind] if o["combo_id"] not in new]
            answers[agent.name][kind] = old + answer[kind]
        return [o for o in answer["valid"] + answer["over_limit"] if o["combo_id"] in chosen]

    trace.add("main", "propose", f"אין תוכנית תקינה, בונים חלופות: {', '.join(chosen)}")
    combos = list(transport.values())
    known = answers["hotels"]["valid"] + answers["hotels"]["over_limit"]  # from the search
    new = [combo for combo in combos if combo["combo_id"] not in {o["transport_combo"] for o in known}]
    hotels = [o for o in known if o["combo_id"] in chosen]
    if new:
        hotels += ask(HotelsAgent(scenario, new, **options), {"transport_combos": new})
    task = {"transport_combos": combos, "hotel_options": hotels,
            "note": "Every option already breaks a rule. Do not break another one. If the budget is already "
                    "broken, spend as little as possible: free and cheap activities first."}
    activities = ask(ActivitiesAgent(scenario, combos, hotels, **options), task)

    hotels = {hotel["combo_id"]: hotel for hotel in hotels}
    for _ in range(MAX_FIXES):
        problems = broken_by_activities(activities, hotels)
        if not problems:
            break
        trace.add("main", "revise", f"activities: הפעילויות חורגות מהתקציב: {len(problems)}")
        activities = ask(ActivitiesAgent(scenario, combos, list(hotels.values()), **options),
                         {**task, "fix_these_problems": problems,
                          "previous_days": {option["combo_id"]: option["days"] for option in activities}})

    alternatives = []
    for option in activities:
        hotel = hotels[option["combo_id"]]
        plan = build_plan(scenario, transport[hotel["transport_combo"]], hotel, option["days"])
        costs = price_plan(scenario, plan, option["relaxes"])
        alternatives.append({**plan, "combo_id": option["combo_id"], "relaxes": option["relaxes"],
                             "budget": {"total": costs["total"], "by_category": costs["by_category"]}})
    return {"violated_constraints": violated_constraints(scenario, world, alternatives, hotels), "alternatives": alternatives}
