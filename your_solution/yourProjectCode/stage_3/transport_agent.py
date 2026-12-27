"""
transport_agent.py  -  the transport agent.

Finds every outbound + return combo for the whole group, to every allowed
destination. The code finds and prices the combos and checks the rules.
Claude goes over the destinations, sorts the combos into valid / over_limit,
and writes the pros, cons and reasons in Hebrew.

The prompt is in prompts/transport.md.
"""
import calendar
import datetime as dt
import os
import sys

from base_agent import BaseAgent, HERE
from budget import budget_problems, spend, start_balance
from output_format import TEXT, TEXTS, check_options, options_schema

sys.path.insert(0, os.path.join(HERE, "..", "Stage_1"))
from world import World, trip_dates  # noqa: E402  (reused from stage 1)

# The fields only this agent has. The shared ones are in output_format.py.
OWN_FIELDS = {"destination": TEXT, "outbound": TEXT, "return": TEXT, "documents": TEXTS}


def add_months(date, months):
    """2027-03-25 + 3 months -> 2027-06-25 (or the last day of a shorter month)."""
    years, month = divmod(date.month - 1 + months, 12)
    year, month = date.year + years, month + 1
    return dt.date(year, month, min(date.day, calendar.monthrange(year, month)[1]))


def passport_problems(scenario, rules):
    """Who can't enter this destination because of their passport, and why."""
    rule = rules["passport"]
    if not rule:
        return []
    end = dt.date.fromisoformat(scenario["trip"]["end_date"])
    needed = add_months(end, rule.get("min_validity_months_after_departure", 0))
    return [f"{t['id']}: passport expires {t['passport_expires']}, must be valid until {needed}"
            for t in scenario["travelers"]
            if dt.date.fromisoformat(t["passport_expires"]) < needed]


def price_transport_combos(scenario, world, city):
    """Every outbound + return combo to a city: hours, cost, money left and broken constraints."""
    dates = trip_dates(scenario)
    rules = world.destination_rules(city)
    # paid by every traveler, whichever ticket they take
    fees = (sum(world.rules["documents"][d]["fee_pp_ils"] for d in rules["documents"])
            + rules["local_transport_pp_per_day"] * len(dates))

    # constraints that depend on the destination, not on the ticket
    broken_by_city = []
    if scenario["abroad_only"] and not rules["abroad"]:
        broken_by_city.append({"relaxes": "abroad_only", "details": ["the destination is in Israel"]})
    passports = passport_problems(scenario, rules)
    if passports:
        broken_by_city.append({"relaxes": "passport", "details": passports})

    combos = []
    for out in world.list_transport(city, "outbound", dates[0]):
        for back in world.list_transport(city, "return", dates[-1]):
            cost_each = out["price_pp"] + back["price_pp"] + fees
            balance = spend(start_balance(scenario), {t["id"]: cost_each for t in scenario["travelers"]})
            over = budget_problems(balance)
            combos.append({
                "combo_id": f"{city}-{len(combos) + 1}",
                "destination": city,
                "outbound": out["id"], "outbound_depart": out["depart"], "outbound_arrive": out["arrive"],
                "return": back["id"], "return_depart": back["depart"], "return_arrive": back["arrive"],
                "documents": rules["documents"],
                **balance,
                "broken": broken_by_city + ([{"relaxes": "budget", "details": over}] if over else []),
            })
    return combos


class TransportAgent(BaseAgent):
    name = "transport"

    def __init__(self, scenario, world=None, **options):
        super().__init__(**options)
        self.scenario = scenario
        self.world = world or World()

    def tool_definitions(self):
        city = {"type": "object",
                "properties": {"city": {"type": "string", "enum": self.scenario["destinations_allowed"]}},
                "required": ["city"], "additionalProperties": False}
        return [
            {"name": "get_destination_rules",
             "description": "Rules for a destination: abroad or not, passport rule, required documents, "
                            "local transport cost per person per day.",
             "input_schema": city},
            {"name": "price_transport_combos",
             "description": "Every outbound + return combo to a destination on the trip dates, for the whole group: "
                            "hours, cost (tickets, documents, local transport), group and personal money left, and "
                            "'broken': the constraints it breaks. An empty 'broken' list means the combo is valid.",
             "input_schema": city},
        ]

    def run_tool(self, name, args):
        if name == "get_destination_rules":
            return self.world.destination_rules(args["city"])
        if name == "price_transport_combos":
            return price_transport_combos(self.scenario, self.world, args["city"])
        raise ValueError(f"unknown tool {name}")

    def output_schema(self):
        def ids(direction):  # a closed list, so Claude can't add words to an id
            return {"type": "string", "enum": [t["id"] for t in self.world.transport if t["direction"] == direction]}

        city = {"type": "string", "enum": self.scenario["destinations_allowed"]}
        return options_schema(self.scenario, {**OWN_FIELDS, "destination": city,
                                              "outbound": ids("outbound"), "return": ids("return")})

    def check(self, answer):
        """Compare the answer with the data. An empty list means it matches."""
        expected = [combo for city in self.scenario["destinations_allowed"]
                    for combo in price_transport_combos(self.scenario, self.world, city)]
        return check_options(answer, expected, OWN_FIELDS)
