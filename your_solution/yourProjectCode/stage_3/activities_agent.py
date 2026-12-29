"""
activities_agent.py  -  the activities agent.

Gets a few transport + hotel combos and builds one plan of activities for each.
The code says what is open, when the group is free and who can join, and checks
the plan with validate.py. Claude builds the plan, fixes it if there are errors,
and writes the pros, cons and reasons in Hebrew.

The prompt is in prompts/activities.md.
"""
import os
import sys

from base_agent import BaseAgent, HERE
from budget import broken_constraints, spend
from output_format import TEXT, TEXTS, check_options, obj, options_schema
from trip_plan import build_plan

sys.path.insert(0, os.path.join(HERE, "..", "Stage_1"))
from checker import check_plan, price_plan  # noqa: E402  (stage 1: runs validate.py)
from world import World, trip_dates  # noqa: E402

WISH_CATEGORY = {"טבע": "nature", "חיי לילה": "nightlife"}  # wishes that an activity can meet


def minutes(time):
    """'08:30' -> 510"""
    return int(time[:2]) * 60 + int(time[3:])


def clock(total):
    """510 -> '08:30'"""
    return f"{total // 60:02d}:{total % 60:02d}"


def free_hours(scenario, world, transport):
    """When the group is free on each date: after it arrives, and until it has to leave."""
    tickets = {t["id"]: t for t in world.transport}
    out, back = tickets[transport["outbound"]], tickets[transport["return"]]
    transfer = world.destination_rules(transport["destination"])["transfer_min"]
    timing = world.rules["timing"]
    buffer = timing["flight_checkin_buffer_min"] if back["mode"] == "flight" else timing["bus_buffer_min"]

    dates = trip_dates(scenario)
    free = {date: [0, 24 * 60] for date in dates}
    free[dates[0]][0] = minutes(out["arrive"]) + transfer
    free[dates[-1]][1] = minutes(back["depart"]) - buffer - transfer
    return free


def who_can_join(scenario, activity):
    """Everyone who can climb the steps, and eat there if it is a restaurant."""
    return [t["id"] for t in scenario["travelers"]
            if (t["max_steps"] is None or activity["steps"] <= t["max_steps"])
            and not (t["dietary"] == "vegetarian" and activity["category"] == "food"
                     and not activity["vegetarian_ok"])]


def list_activities(scenario, world, transport):
    """The activities in the city, and which of them fit into the free hours of each date."""
    city = transport["destination"]
    fields = ["id", "name", "category", "price_pp", "duration_min", "quiet", "steps", "notes"]
    days = {}
    for date, (start, end) in free_hours(scenario, world, transport).items():
        days[date] = {}
        for activity in world.list_activities(city, date):
            opens, closes = (minutes(time) for time in activity["hours_today"])
            opens, closes = max(opens, start), min(closes, end)
            if closes - opens >= activity["duration_min"]:
                days[date][activity["id"]] = f"{clock(opens)}-{clock(closes)}"
    return {
        "activities": [{**{field: a[field] for field in fields}, "can_join": who_can_join(scenario, a)}
                       for a in world.list_activities(city)],
        "possible_hours": days,
    }


def group_problems(scenario, days):
    """Our own rules, that validate.py doesn't check: no empty full day, and nobody always alone."""
    problems = [f"{date}: a full day with no activity"
                for date in trip_dates(scenario)[1:-1] if not days.get(date)]
    together = {who for items in days.values() for item in items
                if len(item["traveler_ids"]) > 1 for who in item["traveler_ids"]}
    problems += [f"{t['id']} has no activity with others"
                 for t in scenario["travelers"] if t["id"] not in together]
    return problems


def missed_wishes(scenario, world, days):
    """Wishes for a kind of activity that the traveler doesn't get, e.g. "itai: חיי לילה"."""
    category = {a["id"]: a["category"] for a in world.activities}
    gets = {(who, category.get(item["activity_id"]))
            for items in days.values() for item in items for who in item["traveler_ids"]}
    return [f"{t['id']}: {wish}" for t in scenario["travelers"] for wish in t["wishes"]
            if wish in WISH_CATEGORY and (t["id"], WISH_CATEGORY[wish]) not in gets]


def wish_ideas(scenario, world, transport, balance, missed):
    """For each missed wish, activities the traveler can join and there is money for, at least for two."""
    ideas = {}
    for text in missed:
        who, wish = text.split(": ")
        money = min(balance["group_left"] / 2, balance["personal_left"].get(who, balance["group_left"]))
        ideas[text] = [a["id"] for a in world.list_activities(transport["destination"])
                       if a["category"] == WISH_CATEGORY[wish] and a["price_pp"] <= money
                       and who in who_can_join(scenario, a)]
    return ideas


def check_days(scenario, world, transport, hotel, days):
    """Check one plan of activities: errors, missed wishes, cost, money left and broken constraints."""
    # validate.py checks hours, steps, food and overlaps. What was already broken, and
    # the budget, are not errors here: they go to 'broken'.
    plan = build_plan(scenario, transport, hotel, days)
    plan["_relax"] = ["budget"] + hotel.get("relaxes", [])
    plan["budget"] = {"total": price_plan(scenario, plan, plan["_relax"])["total"]}
    errors = check_plan(scenario, plan)["errors"] + group_problems(scenario, days)

    price = {a["id"]: a["price_pp"] for a in world.activities}
    cost = {t["id"]: 0 for t in scenario["travelers"]}
    for items in days.values():
        for item in items:
            for who in item["traveler_ids"]:
                cost[who] += price.get(item["activity_id"], 0)
    balance = spend(hotel, cost)
    missed = missed_wishes(scenario, world, days)
    return {
        "errors": errors,
        "missed_wishes": missed,
        "wish_ideas": wish_ideas(scenario, world, transport, balance, missed),
        **balance,
        "broken": broken_constraints(hotel, balance),
    }


class ActivitiesAgent(BaseAgent):
    name = "activities"

    def __init__(self, scenario, transport_combos, hotel_options, world=None, **options):
        super().__init__(**options)
        self.scenario = scenario
        self.world = world or World()
        transport = {combo["combo_id"]: combo for combo in transport_combos}
        # combo id -> its transport and its hotel
        self.combos = {hotel["combo_id"]: (transport[hotel["transport_combo"]], hotel)
                       for hotel in hotel_options}
        self.last_days = {}  # combo id -> the days Claude checked last

    def run(self, task):
        """Claude's answer, plus the days of each plan. Claude doesn't write the days again:
        the code takes them from the last check, so they can't change by mistake."""
        answer = super().run(task)
        for plan in answer["valid"] + answer["over_limit"]:
            plan["days"] = self.last_days.get(plan["combo_id"], {})
        return answer

    def days_schema(self):
        """Every date is a required field, so no day can be forgotten."""
        traveler = {"type": "string", "enum": [t["id"] for t in self.scenario["travelers"]]}
        item = obj({"activity_id": TEXT, "start": TEXT, "end": TEXT,
                    "traveler_ids": {"type": "array", "items": traveler}})
        return obj({date: {"type": "array", "items": item} for date in trip_dates(self.scenario)})

    def tool_definitions(self):
        combo = {"type": "string", "enum": list(self.combos)}
        return [
            {"name": "list_activities",
             "description": "Every activity in the city of a combo, with its price and who can join, and "
                            "'possible_hours': for each date, the activities that fit and the hours they must stay "
                            "within (opening hours, after the group arrives and before it leaves).",
             "input_schema": obj({"combo": combo})},
            {"name": "check_days",
             "description": "Check a plan of activities for a combo. Returns 'errors' that must be fixed, missed "
                            "wishes, 'wish_ideas' that can still meet them, cost so far (transport + hotel + "
                            "activities), group and personal money left, and 'broken': the constraints it breaks. Times are HH:MM.",
             "input_schema": obj({"combo": combo, "days": self.days_schema()})},
        ]

    def run_tool(self, name, args):
        transport, hotel = self.combos[args["combo"]]
        if name == "list_activities":
            return list_activities(self.scenario, self.world, transport)
        if name == "check_days":
            self.last_days[args["combo"]] = args["days"]
            return check_days(self.scenario, self.world, transport, hotel, args["days"])
        raise ValueError(f"unknown tool {name}")

    def output_schema(self):
        return options_schema(self.scenario, {"missed_wishes": TEXTS})

    def check(self, answer):
        """Check every plan again, and compare the numbers. An empty list means all is well."""
        plans = {plan["combo_id"]: plan["days"] for plan in answer["valid"] + answer["over_limit"]}
        expected, problems = [], []
        for cid, (transport, hotel) in self.combos.items():
            result = check_days(self.scenario, self.world, transport, hotel, plans.get(cid, {}))
            expected.append({"combo_id": cid, **result})
            if cid in plans:
                problems += [f"{cid}: {error}" for error in result["errors"]]
        return check_options(answer, expected, ["missed_wishes"]) + problems
