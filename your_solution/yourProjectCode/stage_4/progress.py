"""
progress.py  -  saves every finished answer during the search, so a run that stopped can continue.

    python run.py s3            something fails in the middle
    python run.py s3 --resume   the saved answers are used again, and only the rest is paid for
"""
import json
import os


class Progress:
    def __init__(self, path, resume=False):
        self.path = path
        self.done = []  # what is finished in this run: [{"agent": ..., "task": ..., "result": ...}]
        self.earlier = []  # what the run that stopped had finished, and was not used again yet
        if resume and os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                self.earlier = json.load(f)

    def take(self, agent, task):
        """The earlier result of this agent for exactly this task, or None. Each result is used once."""
        for step in self.earlier:
            if step["agent"] == agent and step["task"] == task:
                self.earlier.remove(step)
                self.add(agent, task, step["result"])
                return step["result"]
        return None

    def add(self, agent, task, result):
        """Save now and not at the end, because the next agent may fail."""
        step = {"agent": agent, "task": task, "result": result}
        self.done.append(json.loads(json.dumps(step)))  # a copy, because the options change later
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.done + self.earlier, f, ensure_ascii=False, indent=2)

    def clear(self):
        """The search is finished, so there is nothing to continue."""
        if os.path.isfile(self.path):
            os.remove(self.path)
