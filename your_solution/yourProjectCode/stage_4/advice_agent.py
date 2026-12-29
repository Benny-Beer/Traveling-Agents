"""
advice_agent.py  -  the travel agent (main) when no plan is possible.

The alternatives are ready and can't change. Claude explains each one, and
writes one question for Noa. The prompt is in Stage_3/prompts/advice.md.
"""
from travel_agent import EXPLANATION, ExplainAgent, Facts, TEXT, World, obj
from constants import ORGANIZER, ORGANIZER_HEBREW


class AdviceAgent(ExplainAgent):
    name = "advice"

    def __init__(self, scenario, found, world=None, **options):
        """found: what search() returned, with the result of find_alternatives()."""
        super().__init__(**options)
        self.scenario = scenario
        self.found = found
        self.facts = Facts(scenario, found["answers"], world or World(),
                           {"status": "infeasible", "alternatives": found["alternatives"]})

    def task(self):
        return {"scenario": self.scenario, "alternatives": self.found["alternatives"],
                "unproven": self.found["unproven"]}

    def full_schema(self):
        """Every alternative is a required field, so none can be forgotten."""
        return obj({"explanations": obj({a["combo_id"]: obj(EXPLANATION) for a in self.found["alternatives"]}),
                    "question_for_human": TEXT})

    def run(self):
        """The full trip_plan of an impossible trip."""
        answer = super().run(self.task())
        return {"scenario_id": self.scenario["scenario_id"], "status": "infeasible",
                "violated_constraints": self.found["violated_constraints"],
                "alternatives": self.found["alternatives"],
                "tradeoffs": [{"traveler_id": ORGANIZER, **explanation} for explanation in answer["explanations"].values()],
                "question_for_human": answer["question_for_human"]}

    def summary(self, plan):
        return f"{len(plan['alternatives'])} חלופות ושאלה ל{ORGANIZER_HEBREW}"
