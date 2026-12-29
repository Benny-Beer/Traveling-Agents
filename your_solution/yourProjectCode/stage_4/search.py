"""
search.py  -  the search loop of the travel agent (main). Plain Python, no AI here.

    transport agent, once -> every combo
    while there are transport combos:     3 of them -> hotels agent
        while there are hotel options:    3 of them -> activities agent
            a valid plan? stop
    nothing left? it is impossible

Try it:  python search.py s3
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "stage_3"))
from activities_agent import ActivitiesAgent, free_hours  # noqa: E402
from constants import BATCH, QUIET  # noqa: E402
from hotels_agent import HotelsAgent  # noqa: E402
from transport_agent import TransportAgent  # noqa: E402
from world import World, load_scenario  # noqa: E402

from run_log import Trace  # noqa: E402

SCENARIOS = os.path.join(HERE, "..", "..", "..", "instructions_and_data", "scenarios")


def ids(options):
    return ", ".join(option["combo_id"] for option in options) or "-"


# ---- which 3 to check first ----
def time_there(scenario, world, transport):
    """Free minutes on the first and the last day. The days between are the same for every combo."""
    days = list(free_hours(scenario, world, transport).values())
    return sum(end - start for start, end in (days[0], days[-1]))


def next_batch(options, rank, checked):
    """The next 3 options: first the best one to each destination, then the best of the rest."""
    left = sorted((o for o in options if o["combo_id"] not in checked), key=rank)
    best_of_city = {}
    for option in left:
        best_of_city.setdefault(option["combo_id"].split("-")[0], option)
    first = list(best_of_city.values())
    batch = (first + [o for o in left if o not in first])[:BATCH]
    checked.update(o["combo_id"] for o in batch)
    return batch


# ---- run one agent ----
def run_checked(agent, task, trace, progress=None):
    """Run an agent and compare its answer with the data. If something is wrong, it gets one more try.

    Returns the answer, and the ids that are still wrong. Those are taken out of the answer.
    progress: where finished answers are saved. An answer that is already there is not asked for again.
    """
    saved = progress.take(agent.name, task) if progress else None
    if saved:
        trace.add(agent.name, "propose", f"מהריצה הקודמת. תקין: {ids(saved['answer']['valid'])} | "
                                         f"חורג: {ids(saved['answer']['over_limit'])}")
        return saved["answer"], set(saved["wrong"])
    answer = agent.run(task)
    problems = agent.check(answer)
    if problems:
        trace.add("main", "revise", f"{agent.name}: {len(problems)} טעויות מול הנתונים, למשל {problems[0]}")
        answer = agent.run({**task, "fix_these_problems": problems})
        problems = agent.check(answer)
    wrong = {problem.split(": ")[0] for problem in problems}
    for kind in ("valid", "over_limit"):
        answer[kind] = [option for option in answer[kind] if option["combo_id"] not in wrong]
    trace.add(agent.name, "propose", f"תקין: {ids(answer['valid'])} | חורג: {ids(answer['over_limit'])}")
    if wrong:
        trace.add("main", "revise", f"{agent.name}: לא נבדקו כמו שצריך: {', '.join(sorted(wrong))}")
    if progress:
        progress.add(agent.name, task, {"answer": answer, "wrong": sorted(wrong)})
    return answer, wrong


# ---- the loop ----
def search(scenario, trace, client=None, progress=None):
    """Look for valid plans.

    Returns:
        plans      the valid plans of the activities agent. Empty: nothing is possible
        answers    everything the agents returned, for the checker
        unproven   ids that an agent got wrong twice. If there are any, we can't say "impossible"
    """
    world = World()
    options = {"world": world, "client": client, "verbose": False}
    answers = {name: {"valid": [], "over_limit": []} for name in ("transport", "hotels", "activities")}
    unproven, checked = set(), set()

    def ask(agent, task):
        answer, wrong = run_checked(agent, task, trace, progress)
        for kind in ("valid", "over_limit"):
            answers[agent.name][kind] += answer[kind]
        unproven.update(wrong)
        return answer

    ask(TransportAgent(scenario, **options), scenario)
    transport = {combo["combo_id"]: combo for combo in answers["transport"]["valid"]}
    wants_quiet = any(QUIET in t["wishes"] for t in scenario["travelers"])
    quiet = {hotel["id"]: hotel["quiet"] for hotel in world.hotels}

    def transport_rank(combo):  # most time there, then the price
        return -time_there(scenario, world, combo), combo["cost_so_far"]

    def hotel_rank(option):  # quiet if somebody wants it, then most time there, then the price
        noisy = wants_quiet and not quiet[option["hotel"]]
        return noisy, -time_there(scenario, world, transport[option["transport_combo"]]), option["cost_so_far"]

    while combos := next_batch(transport.values(), transport_rank, checked):
        trace.add("main", "propose", f"לסוכן המלונות: {ids(combos)}")
        hotels = ask(HotelsAgent(scenario, combos, **options),
                     {"scenario": scenario, "transport_combos": combos})
        while pairs := next_batch(hotels["valid"], hotel_rank, checked):
            trace.add("main", "propose", f"לסוכן הפעילויות: {ids(pairs)}")
            used = [combo for combo in combos if combo["combo_id"] in {p["transport_combo"] for p in pairs}]
            plans = ask(ActivitiesAgent(scenario, used, pairs, **options),
                        {"scenario": scenario, "transport_combos": used, "hotel_options": pairs})
            if plans["valid"]:
                return {"plans": plans["valid"], "answers": answers, "unproven": unproven}
    return {"plans": [], "answers": answers, "unproven": unproven}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python search.py <s1|s2|s3|s4>")
    found = search(load_scenario(os.path.join(SCENARIOS, f"{sys.argv[1]}.json")), Trace())
    print(f"\nvalid plans: {len(found['plans'])}")
    for plan in found["plans"]:
        print(f"  {plan['combo_id']}: {plan['cost_so_far']} ILS, missed wishes: {plan['missed_wishes'] or 'none'}")
    if found["unproven"]:
        print("  not checked properly:", ", ".join(sorted(found["unproven"])))
