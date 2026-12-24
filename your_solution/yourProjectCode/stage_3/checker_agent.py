"""
checker_agent.py  -  the checker. The only agent that may reject a plan.

Checks a full plan and its explanations, from the cheap check to the expensive one:
    1. code     validate.py. If it finds errors, stop here.
    2. code     every explanation has real sources, and its numbers appear in them
    3. Claude   reads every explanation and checks that it is true
It only reports problems. The main agent decides who fixes them.

The prompt is in prompts/checker.md.
"""
import json
import os
import re
import sys

from activities_agent import missed_wishes
from base_agent import BaseAgent, HERE
from output_format import TEXT, obj
from transport_agent import passport_problems

sys.path.insert(0, os.path.join(HERE, "..", "Stage_1"))
from checker import check_plan, price_plan  # noqa: E402  (stage 1: runs validate.py)
from world import World  # noqa: E402

TYPES = ["must_fix", "quality"]
AGENTS = ["main", "transport", "hotels", "activities"]
# the first word of a validate.py error -> who fixes it. Everyone else: the main agent
FIXED_BY = {"lodging": "hotels", "activity": "activities", "grounding": "activities", "dietary": "activities",
            "timing": "activities", "overlap": "activities", "days": "activities"}


def explanation_text(explanation):
    return " ".join(explanation[field] for field in ("issue", "decision", "reason"))


def big_numbers(text):
    """The numbers from 100 up: '30,000 ש"ח ו-5 לילות' -> {30000}. Claude checks the small ones."""
    numbers = {int(n.replace(",", "")) for n in re.findall(r"\d[\d,]*", text) if n.replace(",", "")}
    return {n for n in numbers if n >= 100}


def problem(quote, wrong, source, fix_by="main", fact=""):
    """A problem that the code found. It is always a must_fix."""
    return {"quote": quote, "what_is_wrong": wrong, "correct_fact": fact, "source": source,
            "type": "must_fix", "fix_by": fix_by, "found_by": "code"}


class CheckerAgent(BaseAgent):
    name = "checker"

    def __init__(self, scenario, plan, answers, world=None, **options):
        """answers: what the other agents returned, {"transport": {...}, "hotels": {...}, "activities": {...}}"""
        super().__init__(**options)
        self.scenario = scenario
        self.plan = plan
        self.answers = answers
        self.world = world or World()

    # ---- the facts ----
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
                return {**traveler, "in_the_plan": self.traveler_in_plan(name)}
        if name == "plan":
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
        return {agent: {kind: [{f: option[f] for f in fields if f in option}
                               for option in answer[kind] if option["combo_id"].startswith(city)]
                        for kind in ("valid", "over_limit")}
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

    # ---- steps 1 and 2: code ----
    def validator_problems(self):
        problems = []
        for error in check_plan(self.scenario, self.plan)["errors"]:
            kind = error.split(":")[0]
            fix_by = FIXED_BY.get(kind, "main")
            if kind == "steps":
                fix_by = "hotels" if re.search(r"\bH-", error) else "activities"
            problems.append(problem(error, error, "validate.py", fix_by))
        return problems

    def source_problems(self):
        """Explanations without a real source, and numbers that are not in the sources."""
        problems = []
        for explanation in self.plan.get("tradeoffs", []):
            text, facts = explanation_text(explanation), ""
            if not explanation.get("sources"):
                problems.append(problem(text, "אין מקור להסבר", "sources"))
                continue
            for source in explanation["sources"]:
                try:
                    facts += json.dumps(self.look_up(source), ensure_ascii=False) + "\n"
                except ValueError:
                    problems.append(problem(text, f"המקור {source} לא קיים", source))
            for number in sorted(big_numbers(text) - big_numbers(facts)):
                problems.append(problem(text, f"המספר {number:,} לא מופיע במקורות של ההסבר",
                                        ", ".join(explanation["sources"])))
        return problems

    # ---- step 3: Claude ----
    def tool_definitions(self):
        return [
            {"name": "look_up",
             "description": "The facts about one id. A hotel, activity, ticket or combo: its data. A destination (ETH, "
                            "ATH, LON): its rules, whose passport is a problem there, and every option the agents found, "
                            "valid or not. A traveler (e.g. itai): their wishes and limits, what they do in the plan, "
                            "with whom, the wishes they miss, and their cost. "
                            "'plan': the total cost and the money left.",
             "input_schema": obj({"id": TEXT})},
        ]

    def run_tool(self, name, args):
        if name == "look_up":
            return self.look_up(args["id"])
        raise ValueError(f"unknown tool {name}")

    def output_schema(self):
        return obj({"problems": {"type": "array", "items": obj({
            "quote": TEXT, "what_is_wrong": TEXT, "correct_fact": TEXT, "source": TEXT,
            "type": {"type": "string", "enum": TYPES},
            "fix_by": {"type": "string", "enum": AGENTS}})}})

    # ---- all three together ----
    def run(self, task):
        problems = self.validator_problems()
        if not problems:
            found = super().run(task)["problems"]
            problems = self.source_problems() + [{**p, "found_by": "claude"} for p in found]
        # the code decides, so a plan with a mistake can never be approved
        return {"approved": all(p["type"] != "must_fix" for p in problems), "problems": problems}
