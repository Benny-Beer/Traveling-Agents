"""
test_search.py  -  tests for the search, with saved answers instead of Claude. No API key, no cost.
"""
import copy

import pytest

from progress import Progress
from run_log import Trace
from search import SCENARIOS, run_checked
from checker_agent import CheckerAgent
from world import load_json, load_scenario

EXAMPLE = SCENARIOS + "/../output-format/"
ANSWER = {"valid": [{"combo_id": "ATH-1"}], "over_limit": []}


class FakeAgent:
    """Answers without Claude, and counts how many times it was asked."""
    name = "hotels"

    def __init__(self, fails=False):
        self.fails = fails
        self.asked = 0

    def run(self, task):
        self.asked += 1
        if self.fails:
            raise RuntimeError("no internet")
        return copy.deepcopy(ANSWER)

    def check(self, answer):
        return []


def test_resume_does_not_ask_again(tmp_path):
    path = str(tmp_path / "progress.json")
    first_run = Progress(path)
    run_checked(FakeAgent(), {"batch": 1}, Trace(), first_run)
    with pytest.raises(RuntimeError):
        run_checked(FakeAgent(fails=True), {"batch": 2}, Trace(), first_run)

    second_run, agent = Progress(path, resume=True), FakeAgent()
    assert run_checked(agent, {"batch": 1}, Trace(), second_run) == (ANSWER, set())
    assert agent.asked == 0  # from the file
    run_checked(agent, {"batch": 2}, Trace(), second_run)
    assert agent.asked == 1  # this one failed, so it is asked again


def test_without_resume_everything_is_asked_again(tmp_path):
    path = str(tmp_path / "progress.json")
    run_checked(FakeAgent(), {"batch": 1}, Trace(), Progress(path))
    agent = FakeAgent()
    run_checked(agent, {"batch": 1}, Trace(), Progress(path))
    assert agent.asked == 1


def test_checker_without_explanations_does_not_call_claude():
    scenario = load_scenario(EXAMPLE + "example_scenario.json")
    plan = {**load_json(EXAMPLE + "example_trip_plan.json"), "tradeoffs": []}
    empty = {"valid": [], "over_limit": []}
    answers = {"transport": empty, "hotels": empty, "activities": empty}
    no_claude = object()  # any call to it is an error
    verdict = CheckerAgent(scenario, plan, answers, client=no_claude).run({"scenario": scenario})
    assert verdict == {"approved": True, "problems": []}
