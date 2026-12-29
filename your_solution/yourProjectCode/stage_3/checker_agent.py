"""
checker_agent.py  -  the checker. The only agent that may reject a plan.

Checks a full plan and its explanations, from the cheap check to the expensive one:
    1. code     validate.py. If it finds errors, stop here.
    2. code     every explanation has real sources, and its numbers appear in them
    3. Claude   reads the explanations and checks that they are true
After a repair, Claude reads only the explanations that were written again. The
code still checks everything.
It only reports problems. The main agent decides who fixes them.

The prompt is in prompts/checker.md.
"""
import json
import os
import re
import sys

from base_agent import BaseAgent, HERE
from facts import LOOK_UP_TOOL, Facts, explanations
from output_format import TEXT, obj

sys.path.insert(0, os.path.join(HERE, "..", "Stage_1"))
from checker import check_plan  # noqa: E402  (stage 1: runs validate.py)
from world import World  # noqa: E402

TYPES = ["must_fix", "quality"]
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


def problem(quote, wrong, source, fix_by="main", number=None):
    """A problem that the code found. It is always a must_fix. number: of the explanation."""
    return {"explanation": number, "quote": quote, "what_is_wrong": wrong, "correct_fact": "", "source": source,
            "type": "must_fix", "fix_by": fix_by, "found_by": "code"}


class CheckerAgent(BaseAgent):
    name = "checker"

    def __init__(self, scenario, plan, answers, world=None, only=None, **options):
        """answers: what the other agents returned, {"transport": {...}, "hotels": {...}, "activities": {...}}
        only: the numbers of the explanations that Claude has to read. None = all of them"""
        super().__init__(**options)
        self.scenario = scenario
        self.plan = plan
        self.facts = Facts(scenario, answers, world or World(), plan)
        self.explanations = explanations(plan)
        self.to_read = {n: text for n, text in self.explanations.items() if only is None or n in only}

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

    def facts_of(self, source):
        """The facts of one source as text, or None if there is no such source."""
        try:
            return json.dumps(self.facts.look_up(source), ensure_ascii=False)
        except ValueError:
            return None

    def add_missing_source(self, explanation, number):
        """A true number whose source is not in the list: add the source. False if the number is in no source."""
        known = ["plan"] + [t["id"] for t in self.scenario["travelers"]]
        known += [source for other in self.explanations.values() for source in other["sources"]]
        for source in dict.fromkeys(known):
            if number in big_numbers(self.facts_of(source) or ""):
                if source not in explanation["sources"]:
                    explanation["sources"].append(source)
                return True
        return False

    def source_problems(self):
        """Explanations with garbled words or without a real source, and numbers that are not in the data."""
        problems = []
        for n, explanation in self.explanations.items():
            text = explanation_text(explanation)
            for word in garbled_words(text):
                problems.append(problem(text, f"מילה משובשת: {word}", "text", number=n))
            if not explanation["sources"]:
                problems.append(problem(text, "אין מקור להסבר", "sources", number=n))
                continue
            facts = {source: self.facts_of(source) for source in explanation["sources"]}
            for source in [source for source, fact in facts.items() if fact is None]:
                problems.append(problem(text, f"המקור {source} לא קיים", source, number=n))
            found = big_numbers("\n".join(fact for fact in facts.values() if fact))
            for number in sorted(big_numbers(text) - found):
                if not self.add_missing_source(explanation, number):
                    problems.append(problem(text, f"המספר {number:,} לא מופיע בנתונים",
                                            ", ".join(explanation["sources"]), number=n))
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
        numbers = [str(n) for n in self.to_read]
        return obj({"checked": obj({number: TEXT for number in numbers}), "problems": {"type": "array", "items": obj({
            "explanation": {"type": "string", "enum": numbers},
            "quote": TEXT, "what_is_wrong": TEXT, "correct_fact": TEXT, "source": TEXT,
            "type": {"type": "string", "enum": TYPES}})}})

    # ---- all three together ----
    def run(self, task):
        broken = self.validator_problems()
        problems = broken or self.source_problems()
        if self.to_read and not broken:  # no explanations? there is nothing for Claude to read
            plan = {key: value for key, value in self.plan.items() if key not in ("tradeoffs", "question_for_human")}
            found = super().run({**task, "plan": plan, "explanations": self.to_read})["problems"]
            # validate.py already said that the plan is fine, so Claude's problems are always in the text
            problems += [{**p, "explanation": int(p["explanation"]), "fix_by": "main", "found_by": "claude"}
                         for p in found]
        # the code decides, so a plan with a mistake can never be approved
        return {"approved": all(p["type"] != "must_fix" for p in problems), "problems": problems}
