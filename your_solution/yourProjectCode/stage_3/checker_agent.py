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

from base_agent import BaseAgent, HERE
from facts import LOOK_UP_TOOL, Facts
from output_format import TEXT, obj

sys.path.insert(0, os.path.join(HERE, "..", "Stage_1"))
from checker import check_plan  # noqa: E402  (stage 1: runs validate.py)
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


def garbled_words(text):
    """Words that mix Hebrew with small English letters: 'שנorkeling'. An id like 'ב-ETH' is fine."""
    return [word for word in text.split() if re.search(r"[א-ת][a-z]|[a-z][א-ת]", word)]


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
        self.facts = Facts(scenario, answers, world or World(), plan)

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
        """Explanations with garbled words or without a real source, and numbers that are not in the sources."""
        problems = []
        for explanation in self.plan.get("tradeoffs", []):
            text, facts = explanation_text(explanation), ""
            for word in garbled_words(text):
                problems.append(problem(text, f"מילה משובשת: {word}", "text"))
            if not explanation.get("sources"):
                problems.append(problem(text, "אין מקור להסבר", "sources"))
                continue
            for source in explanation["sources"]:
                try:
                    facts += json.dumps(self.facts.look_up(source), ensure_ascii=False) + "\n"
                except ValueError:
                    problems.append(problem(text, f"המקור {source} לא קיים", source))
            for number in sorted(big_numbers(text) - big_numbers(facts)):
                problems.append(problem(text, f"המספר {number:,} לא מופיע במקורות של ההסבר",
                                        ", ".join(explanation["sources"])))
        return problems

    # ---- step 3: Claude ----
    def tool_definitions(self):
        return [LOOK_UP_TOOL]

    def run_tool(self, name, args):
        if name == "look_up":
            return self.facts.look_up(args["id"])
        raise ValueError(f"unknown tool {name}")

    def output_schema(self):
        # a required field for every explanation, so Claude can't skip one
        numbers = [str(n) for n in range(1, len(self.plan["tradeoffs"]) + 1)]
        return obj({"checked": obj({number: TEXT for number in numbers}), "problems": {"type": "array", "items": obj({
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
