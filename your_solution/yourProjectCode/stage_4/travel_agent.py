"""
travel_agent.py  -  the travel agent (main): chooses a plan and explains it to Noa.

Claude chooses one of the valid plans and writes the explanations. The code puts
the plan itself together, so Claude can't change a price, a time or an id.

The prompt is in stage_3/prompts/main.md, next to the others.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "stage_3"))
from base_agent import BaseAgent  # noqa: E402
from constants import ORGANIZER_NAME  # noqa: E402
from facts import LOOK_UP_TOOL, Facts, clear_price, explanations  # noqa: E402
from output_format import TEXT, TEXTS, obj  # noqa: E402
from trip_plan import build_plan  # noqa: E402
from checker import price_plan  # noqa: E402  (stage 1)
from world import World  # noqa: E402


def hours_together(scenario, world, days):
    """Hours of activities that the whole group does together."""
    minutes = {a["id"]: a["duration_min"] for a in world.activities}
    return sum(minutes[item["activity_id"]] for items in days.values() for item in items
               if len(item["traveler_ids"]) == len(scenario["travelers"])) / 60


EXPLANATION = {"issue": TEXT, "decision": TEXT, "reason": TEXT, "sources": TEXTS}


class ExplainAgent(BaseAgent):
    """Shared by the travel agent and the advice agent: look_up, and writing only the wrong explanations again."""
    fixing = None  # during a repair: the numbers of the wrong explanations

    def tool_definitions(self):
        return [LOOK_UP_TOOL]

    def run_tool(self, name, args):
        if name == "look_up":
            return self.facts.look_up(args["id"])
        raise ValueError(f"unknown tool {name}")

    def output_schema(self):
        """In a repair: only the wrong explanations. The last text of an impossible trip is the question."""
        if not self.fixing:
            return self.full_schema()
        return obj({str(n): obj(EXPLANATION) if n <= self.fixing["explanations"] else TEXT
                    for n in self.fixing["numbers"]})

    def rewrite(self, plan, problems):
        """Claude writes the wrong explanations again. The code keeps all the others, so they can't change."""
        texts = explanations(plan)
        self.fixing = {"numbers": sorted({p["explanation"] for p in problems if p["type"] == "must_fix"}),
                       "explanations": len(plan["tradeoffs"])}
        wrong = {n: {**texts[n], "problems": [p for p in problems if p["explanation"] == n]}
                 for n in self.fixing["numbers"]}
        answer = BaseAgent.run(self, {**self.task(), "fix_explanations": wrong})
        self.fixing = None
        plan = {**plan, "tradeoffs": list(plan["tradeoffs"])}
        for number, text in answer.items():
            if isinstance(text, str):
                plan["question_for_human"] = text
            else:
                plan["tradeoffs"][int(number) - 1] = {**plan["tradeoffs"][int(number) - 1], **text}
        return plan


class TravelAgent(ExplainAgent):
    name = "main"

    def __init__(self, scenario, found, world=None, **options):
        """found: what search() returned."""
        super().__init__(**options)
        self.scenario = scenario
        self.chosen = None  # the combo id of the plan
        self.facts = Facts(scenario, found["answers"], world or World())
        for option in found["plans"] + found["answers"]["activities"]["valid"]:
            option["hours_together"] = hours_together(scenario, self.facts.world, option["days"])
            self.facts.add_missed_quiet(option)
        transport = {o["combo_id"]: o for o in found["answers"]["transport"]["valid"]}
        hotels = {o["combo_id"]: o for o in found["answers"]["hotels"]["valid"]}
        # combo id -> its three parts
        self.parts = {plan["combo_id"]: {"transport": transport[hotels[plan["combo_id"]]["transport_combo"]],
                                         "hotel": hotels[plan["combo_id"]],
                                         "activities": plan} for plan in found["plans"]}

    def choose_plan(self, combo_id):
        """Build the full trip_plan. From now on, look_up knows it too."""
        parts = self.parts[combo_id]
        plan = build_plan(self.scenario, parts["transport"], parts["hotel"], parts["activities"]["days"])
        costs = price_plan(self.scenario, plan)
        plan["budget"] = {"total": costs["total"], "by_category": costs["by_category"]}
        self.facts.plan = plan
        self.chosen = combo_id
        return {"chosen": combo_id, **costs}

    # ---- repairs: repair.py calls these ----
    def drop_plan(self):
        """The chosen plan can't be fixed. Next time, choose another one."""
        del self.parts[self.chosen]
        self.chosen = self.facts.plan = None

    def replace_activities(self, option):
        """New days for the chosen plan. Everything else stays."""
        option["hours_together"] = hours_together(self.scenario, self.facts.world, option["days"])
        self.facts.add_missed_quiet(option)
        valid = self.facts.answers["activities"]["valid"]
        valid[:] = [option if old["combo_id"] == self.chosen else old for old in valid]
        self.parts[self.chosen]["activities"] = option
        self.choose_plan(self.chosen)

    def summary(self, plan):
        return f"{self.chosen}, {plan['budget']['total']} ILS, {len(plan['tradeoffs'])} הסברים"

    # ---- what Claude gets ----
    def tool_definitions(self):
        if self.chosen:  # the plan can't change any more, only the explanations
            return super().tool_definitions()
        return [
            {"name": "choose_plan",
             "description": f"Choose the plan for {ORGANIZER_NAME}. After this, look_up shows what each traveler does in it.",
             "input_schema": obj({"combo_id": {"type": "string", "enum": list(self.parts)}})},
            LOOK_UP_TOOL,
        ]

    def run_tool(self, name, args):
        if name == "choose_plan":
            return self.choose_plan(args["combo_id"])
        return super().run_tool(name, args)

    def task(self):
        plans = {combo_id: {agent: clear_price(agent, option) for agent, option in parts.items()}
                 for combo_id, parts in self.parts.items()}
        return {"scenario": self.scenario, "plans": plans, "chosen": self.chosen}

    def full_schema(self):
        traveler = {"type": "string", "enum": [t["id"] for t in self.scenario["travelers"]]}
        return obj({"tradeoffs": {"type": "array", "items": obj({
            "traveler_id": traveler, **EXPLANATION})}})

    def run(self):
        """The full trip_plan, with the explanations."""
        answer = super().run(self.task())
        if not self.facts.plan:
            raise RuntimeError("main: wrote explanations without choosing a plan")
        return {**self.facts.plan, "tradeoffs": answer["tradeoffs"]}
