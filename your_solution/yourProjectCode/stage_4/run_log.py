"""
run_log.py  -  the log of a run: who did what, in which order.

Every message goes through the travel agent (main), and every message gets one
line here. At the end the list is saved as trace_<scenario>.json.
"""


class Trace:
    def __init__(self):
        self.lines = []
        self.rounds = []  # the explanations and the problems of every round. repair.py fills it
        self.round = 1  # the repair round, 1 to 3. repair.py moves it forward

    def add(self, agent, action, summary):
        """action: propose, veto, revise, approve or escalate."""
        self.lines.append({"step": len(self.lines) + 1, "agent": agent, "action": action,
                           "summary": summary, "round": self.round})
        print(f"  {len(self.lines):>2}. [{agent}] {action}: {summary}")
