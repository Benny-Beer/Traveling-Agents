"""
facts.py  -  the look_up tool, shared by the main agent and the checker.

The one who writes the explanations and the one who checks them see the same
facts, and the same number for each explanation. Plain Python, no AI.
"""
import os
import sys

from activities_agent import missed_wishes
from base_agent import HERE
from constants import QUIET
from output_format import TEXT, obj
from transport_agent import passport_problems

sys.path.insert(0, os.path.join(HERE, "..", "Stage_1"))
from checker import price_plan  # noqa: E402  (stage 1: runs validate.py)
from world import weekday  # noqa: E402

LOOK_UP_TOOL = {
    "name": "look_up",
    "description": "The facts about one id. A hotel, activity, ticket, document or combo: its data. A destination (ETH, ATH, "
                   "LON): its rules, whose passport is a problem there, and every option the agents found, valid or "
                   "not. A traveler (e.g. itai): their wishes and limits, what they do in the plan (or in every "
                   "alternative), with whom, the wishes they miss, and their cost. 'plan': the total cost and the "
                   "money left. "
                   "'scenario': the dates, the group budget and whether the trip must be abroad.",
    "input_schema": obj({"id": TEXT}),
}

# what the cost of each agent's option includes
COST_INCLUDES = {"transport": "transport and documents", "hotels": "transport, documents and hotel",
                 "activities": "the whole plan"}


def clear_price(agent, option):
    """After the activities, cost_so_far is the price of the whole plan, so call it that.
    With the old name, 27,730 for a whole plan was read as "the cost of the activities"."""
    if agent != "activities":
        return option
    return {"whole_plan_cost" if key == "cost_so_far" else key: value for key, value in option.items()}


def missed_quiet(scenario, world, hotel_id):
    """The travelers who asked for quiet and got a noisy hotel: ["noa: שקט"]. The activities agent
    can't change the hotel, so its missed_wishes are only about activities."""
    quiet = {hotel["id"]: hotel["quiet"] for hotel in world.hotels}[hotel_id]
    return [f"{t['id']}: {QUIET}" for t in scenario["travelers"] if QUIET in t["wishes"] and not quiet]


def explanations(plan):
    """Every text that Noa reads, with its number: {1: {...}, 2: {...}}. The question is the last one."""
    texts = list(plan.get("tradeoffs", []))
    if plan["status"] == "infeasible":
        texts.append({"issue": "", "decision": "", "reason": plan["question_for_human"],
                      "sources": ["scenario"] + [a["combo_id"] for a in plan["alternatives"]]})
    return dict(enumerate(texts, 1))


class Facts:
    def __init__(self, scenario, answers, world, plan=None):
        """answers: what the agents returned, {"transport": {...}, "hotels": {...}, "activities": {...}}"""
        self.scenario = scenario
        self.answers = answers
        self.world = world
        self.plan = plan  # None until a plan is chosen
        for option in answers["activities"]["valid"] + answers["activities"]["over_limit"]:
            self.add_missed_quiet(option)

    def add_missed_quiet(self, option):
        """Add the quiet wish to the missed wishes of a full option, e.g. LON-2+H-LON-3. Only once."""
        missed = missed_quiet(self.scenario, self.world, option["combo_id"].split("+")[1])
        option["missed_wishes"] = [w for w in option["missed_wishes"] if w not in missed] + missed

    def look_up(self, name):
        """Everything we know about one id."""
        for ticket in self.world.transport:
            if ticket["id"] == name:
                date = self.scenario["trip"]["start_date" if ticket["direction"] == "outbound" else "end_date"]
                return {**ticket, "trip_date": date, "runs_on_trip_date": weekday(date) in ticket["days"]}
        for record in self.world.hotels + self.world.activities:
            if record["id"] == name:
                return record
        if name in self.world.rules["documents"]:
            return self.world.rules["documents"][name]
        if name in self.scenario["destinations_allowed"]:
            rules = self.world.destination_rules(name)
            return {"rules": rules, "passport_problems": passport_problems(self.scenario, rules),
                    "status": self.status_of(name),
                    "options_found": self.options_in(name)}
        for traveler in self.scenario["travelers"]:
            if traveler["id"] == name:
                return {**traveler, **self.traveler_in_plans(name)}
        if name in ("scenario", self.scenario["scenario_id"]):
            return {key: self.scenario[key] for key in ("trip", "group_budget_ils", "abroad_only", "destinations_allowed")}
        if name == "plan" and self.plan and self.plan["status"] == "feasible":
            costs = price_plan(self.scenario, self.plan)
            return {**costs, "group_budget": self.scenario["group_budget_ils"],
                    "group_left": self.scenario["group_budget_ils"] - costs["total"]}
        found = {agent: clear_price(agent, option) for agent, answer in self.answers.items()
                 for option in answer["valid"] + answer["over_limit"] if option["combo_id"] == name}
        for alternative in (self.plan or {}).get("alternatives", []):
            if alternative["combo_id"] == name:
                found["budget"] = alternative["budget"]
        if not found:
            raise ValueError(f"there is no '{name}'")
        return found

    def status_of(self, city):
        """Is a full plan possible in this destination? The code decides, so Claude doesn't have to guess."""
        def found(agent, kind):
            return [o for o in self.answers[agent][kind] if o["combo_id"].startswith(city)]
        if found("activities", "valid"):
            return "possible"
        hotels = found("hotels", "valid") + found("hotels", "over_limit")
        activities = found("activities", "valid") + found("activities", "over_limit")
        checked = {o["transport_combo"] for o in hotels} | {o["combo_id"] for o in activities}
        if any(o["combo_id"] not in checked for o in found("transport", "valid") + found("hotels", "valid")):
            return "not fully checked"
        return "no valid option"
    
    def options_in(self, city):
        """A short list of what the agents found in a destination, valid or not."""
        fields = ["combo_id", "cost_so_far", "group_left", "personal_left", "relaxes", "reason", "missed_wishes"]
        return {agent: {"cost_includes": COST_INCLUDES[agent],
                        **{kind: [clear_price(agent, {f: option[f] for f in fields if f in option})
                               for option in answer[kind] if option["combo_id"].startswith(city)]
                        for kind in ("valid", "over_limit")}}
                for agent, answer in self.answers.items()}

    def traveler_in_plans(self, who):
        """The traveler in the chosen plan, or in every alternative when no plan is possible."""
        if not self.plan:
            return {}
        if self.plan["status"] == "infeasible":
            return {"in_the_alternatives": {alternative["combo_id"]: self.traveler_in_plan(who, alternative)
                                            for alternative in self.plan["alternatives"]}}
        return {"in_the_plan": self.traveler_in_plan(who, self.plan)}

    def traveler_in_plan(self, who, plan):
        """What one traveler does in one plan, with whom, and what it costs them."""
        activities = {a["id"]: a for a in self.world.activities}
        does = [{"date": day["date"], "start": item["start"], "end": item["end"], "activity_id": item["activity_id"],
                 "name": activities[item["activity_id"]]["name"],
                 "category": activities[item["activity_id"]]["category"],
                "steps": activities[item["activity_id"]]["steps"],
                 **({"vegetarian_ok": activities[item["activity_id"]]["vegetarian_ok"]}
                    if activities[item["activity_id"]]["category"] == "food" else {}),
                 "with": [other for other in item["traveler_ids"] if other != who]}
                for day in plan["days"] for item in day["items"] if who in item["traveler_ids"]]
        days = {day["date"]: day["items"] for day in plan["days"]}
        missed = (missed_wishes(self.scenario, self.world, days)
                  + missed_quiet(self.scenario, self.world, plan["lodging"][0]["hotel_id"]))
        return {"whole_trip_cost": price_plan(self.scenario, plan)["per_traveler"][who], "activities": does,
                "missed_wishes": [text for text in missed if text.startswith(f"{who}: ")]}
