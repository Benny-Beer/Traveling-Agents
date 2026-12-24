"""
hotels_agent.py  -  the hotels agent.

Gets a few transport combos and finds every hotel that fits each of them: one
hotel for the whole group, for the whole trip. The code removes hotels with too
many steps and calculates the prices. Claude decides who shares a room and
writes the pros, cons and reasons in Hebrew.

The prompt is in prompts/hotels.md.
"""
import os
import sys

from base_agent import BaseAgent, HERE
from budget import broken_constraints, spend
from output_format import TEXT, check_options, obj, options_schema

sys.path.insert(0, os.path.join(HERE, "..", "Stage_1"))
from world import World, trip_dates  # noqa: E402  (reused from stage 1)

# The fields only this agent has, and that must match the data. Claude decides
# the rooms by itself, so they are checked separately, in room_problems().
OWN_FIELDS = {"transport_combo": TEXT, "hotel": TEXT}


def room_names(scenario):
    """The rooms the group needs: 5 travelers -> double_1, double_2, single."""
    people = len(scenario["travelers"])
    return [f"double_{n + 1}" for n in range(people // 2)] + ["single"] * (people % 2)


def lodging_cost(scenario, hotel):
    """What each traveler pays for the whole stay. A traveler with a personal budget is in a double."""
    nights = len(trip_dates(scenario)) - 1
    price = hotel["room_price_per_night"]
    beds = []  # the price of each bed, doubles first
    for room in room_names(scenario):
        beds += [price["single"] * nights] if room == "single" else [price["double"] * nights // 2] * 2
    capped_first = sorted(scenario["travelers"], key=lambda t: t["personal_budget_ils"] is None)
    return {t["id"]: bed for t, bed in zip(capped_first, beds)}


def price_hotels(scenario, world, transport):
    """Every reachable hotel for one transport combo: cost, money left and broken constraints."""
    limits = [t["max_steps"] for t in scenario["travelers"] if t["max_steps"] is not None]
    options = []
    for hotel in world.list_hotels(transport["destination"], min(limits, default=None)):
        balance = spend(transport, lodging_cost(scenario, hotel))
        options.append({
            "combo_id": f"{transport['combo_id']}+{hotel['id']}",
            "transport_combo": transport["combo_id"],
            "hotel": hotel["id"],
            "name": hotel["name"], "stars": hotel["stars"], "quiet": hotel["quiet"],
            "steps": hotel["steps"], "notes": hotel["notes"],
            **balance,
            "broken": broken_constraints(transport, balance),
        })
    return options


def rooms_schema(scenario):
    """One room for each traveler, e.g. {"noa": "single", "dana": "double_1", ...}.

    Every traveler is a required field, so Claude can't leave anyone without a bed.
    A traveler with a personal budget can't get the single, because it isn't on their list.
    """
    rooms = room_names(scenario)
    doubles = [room for room in rooms if room != "single"]
    return obj({t["id"]: {"type": "string", "enum": rooms if t["personal_budget_ils"] is None else doubles}
                for t in scenario["travelers"]})


def room_problems(scenario, option):
    """Check that there are two people in every double and one in the single."""
    problems = []
    for room in room_names(scenario):
        people = [who for who, their_room in option["rooms"].items() if their_room == room]
        if len(people) != (1 if room == "single" else 2):
            problems.append(f"{option['combo_id']}: {room} has {len(people)} people: {people}")
    return problems


class HotelsAgent(BaseAgent):
    name = "hotels"

    def __init__(self, scenario, transport_combos, world=None, **options):
        super().__init__(**options)
        self.scenario = scenario
        self.transport = {combo["combo_id"]: combo for combo in transport_combos}
        self.world = world or World()

    def tool_definitions(self):
        return [
            {"name": "price_hotels",
             "description": "Every hotel that fits one transport combo and has few enough steps for everyone: "
                            "quiet or not, notes, cost so far (transport + hotel), group and personal money left, "
                            "and 'broken': the constraints it breaks. An empty 'broken' list means the option is valid.",
             "input_schema": {"type": "object",
                              "properties": {"transport_combo": {"type": "string", "enum": list(self.transport)}},
                              "required": ["transport_combo"], "additionalProperties": False}},
        ]

    def run_tool(self, name, args):
        if name == "price_hotels":
            return price_hotels(self.scenario, self.world, self.transport[args["transport_combo"]])
        raise ValueError(f"unknown tool {name}")

    def output_schema(self):
        return options_schema(self.scenario, {**OWN_FIELDS, "rooms": rooms_schema(self.scenario)})

    def check(self, answer):
        """Compare the answer with the data. An empty list means it matches."""
        expected = [option for transport in self.transport.values()
                    for option in price_hotels(self.scenario, self.world, transport)]
        problems = check_options(answer, expected, OWN_FIELDS)
        for option in answer["valid"] + answer["over_limit"]:
            problems += room_problems(self.scenario, option)
        return problems
