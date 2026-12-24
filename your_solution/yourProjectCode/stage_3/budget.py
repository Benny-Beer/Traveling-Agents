"""
budget.py  -  shared by all the agents: how much money is left.

Every agent spends from the same budget, so a "balance" moves from agent to
agent: what was spent so far, what the group has left, and what each traveler
with a personal budget has left. Plain Python, no AI.
"""


def start_balance(scenario):
    """The money before anything is bought."""
    return {
        "cost_so_far": 0,
        "group_left": scenario["group_budget_ils"],
        "personal_left": {t["id"]: t["personal_budget_ils"]
                          for t in scenario["travelers"]
                          if t["personal_budget_ils"] is not None},
    }


def spend(balance, cost_by_traveler):
    """A new balance after a purchase. cost_by_traveler: {"noa": 3125, "ran": 3125, ...}"""
    total = sum(cost_by_traveler.values())
    return {
        "cost_so_far": balance["cost_so_far"] + total,
        "group_left": balance["group_left"] - total,
        "personal_left": {who: left - cost_by_traveler.get(who, 0)
                          for who, left in balance["personal_left"].items()},
    }


def budget_problems(balance):
    """Who is over budget, and by how much. An empty list means all is well."""
    problems = [f"{who} is {-left} ILS over their personal budget"
                for who, left in balance["personal_left"].items() if left < 0]
    if balance["group_left"] < 0:
        problems.append(f"the group is {-balance['group_left']} ILS over budget")
    return problems


def broken_constraints(previous, balance):
    """The constraints an option breaks: what the agent before already broke, and the budget now."""
    broken = [{"relaxes": name, "details": [previous["reason"]]}
              for name in previous.get("relaxes", []) if name != "budget"]
    over = budget_problems(balance)
    return broken + ([{"relaxes": "budget", "details": over}] if over else [])
