"""
facts.py  -  the look_up tool, shared by the main agent and the checker.

The one who writes the explanations and the one who checks them see the same
facts. Plain Python, no AI.
"""
import os
import sys

from activities_agent import missed_wishes
from base_agent import HERE
from output_format import TEXT, obj
from transport_agent import passport_problems

sys.path.insert(0, os.path.join(HERE, "..", "Stage_1"))
from checker import price_plan  # noqa: E402  (stage 1: runs validate.py)

LOOK_UP_TOOL = {
    "name": "look_up",
    "description": "The facts about one id. A hotel, activity, ticket or combo: its data. A destination (ETH, ATH, "
                   "LON): its rules, whose passport is a problem there, and every option the agents found, valid or "
                   "not. A traveler (e.g. itai): their wishes and limits, what they do in the plan, with whom, the "
                   "wishes they miss, and their cost. 'plan': the total cost and the money left.",
    "input_schema": obj({"id": TEXT}),
}

# what the cost of each agent's option includes. Without this, 27,730 for a whole
# plan was read as "the cost of the activities"
COST_INCLUDES = {"transport": "transport and documents", "hotels": "transport, documents and hotel",
                 "activities": "the whole plan, not only the activities"}


class Facts:
    def __init__(self, scenario, answers, world, plan=None):
        """answers: what the agents returned, {"transport": {...}, "hotels": {...}, "activities": {...}}"""
        self.scenario = scenario
        self.answers = answers
        self.world = world
        self.plan = plan

    def look_up(self, name):
        """Everything we know about one id."""
        for record in self.world.hotels + self.world.activities + self.world.transport:
            if record["id"] == name:
                return record
        if name in self.scenario["destinations_allowed"]:
            rules = self.world.destination_rules(name)
            return {"rules": rules, "passport_problems": passport_problems(self.scenario, rules),
                    "options_found": self.options_in(name)}
        for traveler in self.scenario["travelers"]:
            if traveler["id"] == name:
                return {**traveler, "in_the_plan": self.traveler_in_plan(name)} if self.plan else traveler
        if name == "plan" and self.plan:
            costs = price_plan(self.scenario, self.plan)
            return {**costs, "group_budget": self.scenario["group_budget_ils"],
                    "group_left": self.scenario["group_budget_ils"] - costs["total"]}
        found = {agent: option for agent, answer in self.answers.items()
                 for option in answer["valid"] + answer["over_limit"] if option["combo_id"] == name}
        if not found:
            raise ValueError(f"there is no '{name}'")
        return found

    def options_in(self, city):
        """A short list of what the agents found in a destination, valid or not."""
        fields = ["combo_id", "cost_so_far", "group_left", "personal_left", "relaxes", "reason"]
        return {agent: {"cost_includes": COST_INCLUDES[agent],
                        **{kind: [{f: option[f] for f in fields if f in option}
                               for option in answer[kind] if option["combo_id"].startswith(city)]
                        for kind in ("valid", "over_limit")}}
                for agent, answer in self.answers.items()}

    def traveler_in_plan(self, who):
        """What one traveler does in the plan, with whom, and what it costs them."""
        activities = {a["id"]: a for a in self.world.activities}
        does = [{"date": day["date"], "start": item["start"], "end": item["end"], "activity_id": item["activity_id"],
                 "name": activities[item["activity_id"]]["name"],
                 "category": activities[item["activity_id"]]["category"],
                 "with": [other for other in item["traveler_ids"] if other != who]}
                for day in self.plan["days"] for item in day["items"] if who in item["traveler_ids"]]
        days = {day["date"]: day["items"] for day in self.plan["days"]}
        missed = [text for text in missed_wishes(self.scenario, self.world, days) if text.startswith(f"{who}: ")]
        return {"cost": price_plan(self.scenario, self.plan)["per_traveler"][who], "activities": does,
                "missed_wishes": missed}
