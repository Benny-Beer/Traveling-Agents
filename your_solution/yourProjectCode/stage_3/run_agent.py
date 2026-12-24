"""
run_agent.py  -  run ONE agent by itself, to test it.

    python run_agent.py transport s3
    python run_agent.py transport s3 --save
    python run_agent.py hotels s3 --save       (uses the saved transport answer)
    python run_agent.py activities s3 --save   (uses the saved hotels answer)
    python run_agent.py checker s3 --save      (an exam, see checker_exam.py)

It prints the agent's answer and compares it with the data.
--save also writes test_input.json and test_output.json to
your_solution/stage3-agents/<agent>-agent/
"""
import json
import os
import sys

from activities_agent import ActivitiesAgent
from base_agent import HERE, MODEL
from checker_agent import CheckerAgent
from checker_exam import grade, load_exam
from hotels_agent import HotelsAgent
from transport_agent import TransportAgent
from world import load_json, load_scenario

REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
AGENTS = ["transport", "hotels", "activities", "checker"]  # add each new agent here, and in prepare()


def agent_folder(agent_name):
    return os.path.join(REPO, "your_solution", "stage3-agents", f"{agent_name}-agent")


def saved_run(agent_name, scenario):
    """The input and the answer that an earlier agent saved for this scenario."""
    folder = agent_folder(agent_name)
    if not os.path.isfile(os.path.join(folder, "test_output.json")):
        sys.exit(f"First run the {agent_name} agent with --save")
    task = load_json(os.path.join(folder, "test_input.json"))
    if task.get("scenario", task) != scenario:
        sys.exit(f"The saved {agent_name} answer is for another scenario. Run that agent again with --save")
    return task, load_json(os.path.join(folder, "test_output.json"))


def first_of_each(answer, field):
    """One option for each value of a field, e.g. the first combo to each destination."""
    first = {}
    for option in answer["valid"] + answer["over_limit"]:
        first.setdefault(option[field], option)
    return list(first.values())


def prepare(agent_name, scenario):
    """The agent, and the task it gets."""
    if agent_name == "transport":
        return TransportAgent(scenario), scenario
    if agent_name == "hotels":
        _, answer = saved_run("transport", scenario)
        combos = first_of_each(answer, "destination")
        return HotelsAgent(scenario, combos), {"scenario": scenario, "transport_combos": combos}
    if agent_name == "activities":
        task, answer = saved_run("hotels", scenario)
        combos, hotels = task["transport_combos"], first_of_each(answer, "transport_combo")
        return (ActivitiesAgent(scenario, combos, hotels),
                {"scenario": scenario, "transport_combos": combos, "hotel_options": hotels})
    if agent_name == "checker":
        plan = load_exam()["plan"]
        if plan["scenario_id"] != scenario["scenario_id"]:
            sys.exit(f"The exam is for {plan['scenario_id']}")
        answers = {name: saved_run(name, scenario)[1] for name in ("transport", "hotels", "activities")}
        return CheckerAgent(scenario, plan, answers), {"scenario": scenario, "plan": plan}


def write_json(folder, name, data):
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("  wrote", os.path.relpath(path, REPO))


def main():
    args = [a for a in sys.argv[1:] if a != "--save"]
    if len(args) != 2 or args[0] not in AGENTS:
        sys.exit(f"Usage: python run_agent.py <{'|'.join(AGENTS)}> <s1|s2|s3|s4> [--save]")
    agent_name, scenario_id = args

    scenario = load_scenario(os.path.join(REPO, "instructions_and_data", "scenarios", f"{scenario_id}.json"))
    print(f"{agent_name} agent, scenario {scenario_id}, {MODEL}")
    agent, task = prepare(agent_name, scenario)
    answer = agent.run(task)

    print(json.dumps(answer, ensure_ascii=False, indent=2))
    print(f"\ntokens {agent.tokens_in:,} in / {agent.tokens_out:,} out")
    if agent_name == "checker":
        print(f"approved: {answer['approved']} | problems: {len(answer['problems'])}")
        problems = grade(load_exam(), answer)
    else:
        print(f"valid: {len(answer['valid'])} | over_limit: {len(answer['over_limit'])}")
        problems = agent.check(answer)
    print("CHECK:", f"{len(problems)} problem(s)" if problems else "all is well")
    for problem in problems:
        print("  x", problem)

    if "--save" in sys.argv:
        folder = agent_folder(agent_name)
        write_json(folder, "test_input.json", task)
        write_json(folder, "test_output.json", answer)


if __name__ == "__main__":
    main()
