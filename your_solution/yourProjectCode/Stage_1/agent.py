"""
agent.py  -  File 3 of the trip-planning agent.  THIS is the agent.

An agent = a model + tools + a loop.
    - The MODEL (Claude) is the brain: it reads the scenario and decides
      what to look up and what plan to build.
    - The TOOLS are the hands and eyes: Python functions from world.py
      (look up flights, hotels, activities) and checker.py (price and
      check a plan). Claude can't touch the data directly. It ASKS for a
      tool call, our code runs the function, and we send the result back.
    - The LOOP is the code below: call Claude -> run the tools it asked
      for -> send results back -> repeat, until it submits a plan.

It is ONE agent. The trace logs two roles, "planner" (Claude proposing)
and "validator" (our checker approving or vetoing), because validate.py
wants to see the propose -> veto -> revise cycle.

Setup (once):
    pip install anthropic
    ant auth login            # or put ANTHROPIC_API_KEY=... in a .env file

Test it on its own (calls the API, costs a little money):
    python agent.py <path to scenario .json>
It prints every tool call, the validator's verdict each round, the trace,
and the final plan. It does NOT write files yet; that is File 4.
"""
import json
import os
import sys

import anthropic

from world import World, load_scenario, trip_dates, weekday
from checker import check_plan, price_plan

try:  # optional: read ANTHROPIC_API_KEY from a .env file if python-dotenv is installed
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Which Claude model is the brain. Cheapest -> strongest:
#   "claude-haiku-5-5"   ($0.10 / $0.50 per million tokens in / out)
#   "claude-sonnet-5-5"  ($2 / $10)
#   "claude-opus-5-5"    ($4 / $20)
# Override without editing: set TRIP_MODEL=claude-haiku-5-5 before running.
MODEL = os.environ.get("TRIP_MODEL", "claude-haiku-5-5")
# $ per million tokens (input, output), for the cost report
PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2.0, 10.0), "claude-opus-5-5": (4.0, 20.0)}
MAX_ROUNDS = 3          # validator.py fails any trace with round > 3
MAX_TURNS = 40          # safety net: stop if the loop runs away

# ---------------------------------------------------------------------------
# 1) The SYSTEM PROMPT: the agent's job description, rules and guardrails.
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = """You are a group-trip planning agent. You plan ONE trip for a group of travelers from a scenario, using ONLY the travel data you get from your tools.

## 1. Role and goal
Build a trip plan that meets every hard constraint, satisfies as many wishes as possible, and explains every unmet wish in `tradeoffs`.
DONE means: submit_plan returned "approved". Either a feasible plan, or an infeasible report with at least 2 valid alternatives.

## 2. Rules, limits and guardrails

### Hard constraints (all must hold)
- Destination is one of `destinations_allowed`. If `abroad_only` is true, it must be abroad (not ETH).
- Every traveler travels: exactly one outbound ticket on trip.start_date and one return ticket on trip.end_date, on a service that runs that weekday.
- Exactly one bed per traveler per night (check_in = start_date, check_out = end_date unless you split stays). single room = 1 person, double = 2.
- Passports: check `get_destination_rules` (ATH needs validity 3 months after the end date; LON needs validity through the stay).
- Required documents (e.g. DOC-UK-ETA for LON) for every traveler, in `documents`.
- Steps: no hotel or activity with more steps than a traveler's `max_steps`.
- Vegetarians only at food activities with vegetarian_ok = true.
- Activities: on a day they are open, within that day's hours (`hours_today`), lasting at least duration_min. No traveler in two activities at the same time.
- First day: activities start only after arrival + transfer_min. Last day: activities end before departure minus the check-in buffer (flight 180 min, bus 30 min) minus transfer_min.
- Budget: total cost <= group_budget_ils, and each traveler's share <= personal_budget_ils if they have one. Use `price_plan` to get the real numbers. Never compute prices yourself.
- `budget.total` must equal the total returned by `price_plan`.

### Guardrails (what you must NOT do)
- Never invent IDs, prices, opening hours or places. Use only IDs returned by your tools.
- Never state a fact about the data from memory. If you did not get it from a tool in this run, look it up.
- Never drop a hard constraint to make a plan "work". If no plan can meet them all, say so (see below).
- Wishes are soft: never break a hard constraint to satisfy a wish.

### If it is impossible
If no plan can meet all hard constraints, submit a plan with:
- "status": "infeasible"
- "violated_constraints": list (in Hebrew) of the constraints that cannot all be met
- "question_for_human": the question (in Hebrew) the organizer must decide
- "alternatives": at least 2 FULL plans (same fields as a feasible plan) each with "relaxes": a list of one or more of "budget", "passport", "abroad_only", "everyone_travels". An alternative must meet every constraint except the ones it relaxes. With "everyone_travels", set its "traveler_ids" to only the people who travel. Use price_plan(plan, relaxes) to price each alternative.

## 3. Tool guidance (WHEN to use each tool)
- get_destination_rules: first, once per allowed destination, before choosing where to go (passport, documents, transfer time, local transport cost).
- list_transport: with city + direction + date, to get only services that run on the start and end dates. Note depart/arrive times for the first- and last-day timing rules.
- list_hotels: pass max_steps = the smallest max_steps in the group, so every hotel returned is reachable for everyone.
- list_activities: once per trip date (with date), so you see only places open that day and their real hours. Use max_steps / category to narrow.
- price_plan: after every draft and after every change. Copy its total and by_category into budget. Check per_traveler against personal budgets.
- submit_plan: only when price_plan shows the plan is within budget and you have re-checked hours, steps and overlaps yourself. Each call uses one of your submissions.
- If a tool returns an error, read it, fix the input and try again. If you cannot get the data you need, say so in your reply. Do not guess.

## 4. Output format (the plan object you pass to submit_plan)
{
  "scenario_id": "...", "status": "feasible", "destination": "ETH|ATH|LON",
  "traveler_ids": [...],
  "transport": [{"transport_id": "...", "date": "YYYY-MM-DD", "traveler_ids": [...]}],
  "lodging": [{"hotel_id": "...", "check_in": "YYYY-MM-DD", "check_out": "YYYY-MM-DD",
               "rooms": [{"room_type": "single|double", "traveler_ids": [...]}]}],
  "days": [{"date": "YYYY-MM-DD", "items": [{"activity_id": "...", "start": "HH:MM", "end": "HH:MM", "traveler_ids": [...]}]}],
  "documents": [{"doc_id": "...", "traveler_ids": [...]}],
  "budget": {"total": <number from price_plan>, "by_category": {...from price_plan...}},
  "tradeoffs": [{"traveler_id": "...", "issue": "...", "decision": "...", "reason": "..."}]
}
Write issue/decision/reason and violated_constraints/question_for_human in Hebrew.

## 5. Examples
Good: Dana has max_steps 10 -> call list_hotels(city, max_steps=10) and list_activities(..., max_steps=10) and pick only from those, or keep Dana off any activity with more steps.
Good: The group goes to LON -> get_destination_rules("LON") says DOC-UK-ETA is required -> add {"doc_id": "DOC-UK-ETA", "traveler_ids": [everyone]} to documents.
Tricky: Every allowed plan costs more than the budget, or a passport is too short for every abroad option and abroad_only is true -> do NOT invent a cheaper price or ignore the rule. Submit status "infeasible", list the violated constraints, ask the organizer one clear question, and give 2+ alternatives, each relaxing a different constraint.

## How to work
1. Read the scenario. Note each traveler's limits and wishes.
2. Look at the rules of each allowed destination and decide where to go.
3. Look up transport, hotels and activities with your tools.
4. Draft the plan, call price_plan, fix the budget if needed.
5. Call submit_plan. A validator checks it. If it returns errors, fix exactly those errors and submit again. You have """ + str(MAX_ROUNDS) + """ submissions in total, so check carefully before submitting."""

# ---------------------------------------------------------------------------
# 2) The TOOLS: what Claude is told it can call (name, description, input schema).
#    Claude only sees these descriptions. The Python that runs them is in run_tool().
# ---------------------------------------------------------------------------
CITY = {"type": "string", "enum": ["ETH", "ATH", "LON"]}
DATE = {"type": "string", "description": "YYYY-MM-DD"}

TOOLS = [
    {
        "name": "get_destination_rules",
        "description": "Rules for a destination: abroad or not, passport rule, required documents, "
                       "transfer_min (airport/station to hotel), local transport cost per person per day.",
        "input_schema": {"type": "object", "properties": {"city": CITY}, "required": ["city"]},
    },
    {
        "name": "list_transport",
        "description": "Flights and buses for a city. direction 'outbound' = from Israel to the city, "
                       "'return' = back. If date is given, only services running on that weekday.",
        "input_schema": {"type": "object", "properties": {
            "city": CITY,
            "direction": {"type": "string", "enum": ["outbound", "return"]},
            "date": DATE}, "required": ["city"]},
    },
    {
        "name": "list_hotels",
        "description": "Hotels in a city with room prices per night (per room, not per person), steps and quiet. "
                       "max_steps filters out hotels with more steps than that.",
        "input_schema": {"type": "object", "properties": {
            "city": CITY, "max_steps": {"type": "integer"}}, "required": ["city"]},
    },
    {
        "name": "list_activities",
        "description": "Activities in a city. If date is given, only those open that day, with 'hours_today'. "
                       "Optional filters: category (nature, culture, food, nightlife, ...), max_steps.",
        "input_schema": {"type": "object", "properties": {
            "city": CITY, "date": DATE, "category": {"type": "string"},
            "max_steps": {"type": "integer"}}, "required": ["city"]},
    },
    {
        "name": "price_plan",
        "description": "Real cost of a draft plan from the data: total, by_category, per_traveler. "
                       "Use it to fill budget.total and to check group and personal budgets. "
                       "relaxes: only when pricing an infeasible alternative.",
        "input_schema": {"type": "object", "properties": {
            "plan": {"type": "object"},
            "relaxes": {"type": "array", "items": {"type": "string",
                        "enum": ["budget", "passport", "abroad_only", "everyone_travels"]}}},
            "required": ["plan"]},
    },
    {
        "name": "submit_plan",
        "description": "Submit your final plan (feasible, or infeasible with alternatives) to the validator. "
                       "Returns 'approved', or a list of errors to fix. Limited number of submissions.",
        "input_schema": {"type": "object", "properties": {"plan": {"type": "object"}},
                         "required": ["plan"]},
    },
]


class TripAgent:
    """One agent: Claude + the tools above + the loop in run()."""

    def __init__(self, scenario, world=None, verbose=True):
        self.scenario = scenario
        self.world = world or World()
        self.client = anthropic.Anthropic()  # finds your key / `ant auth login` by itself
        self.verbose = verbose
        self.trace = []        # the run log -> trace_<id>.json
        self.round = 0         # how many times the plan was submitted
        self.final_plan = None
        self.approved = False
        self.tokens_in = 0     # cost tracking: tokens sent to Claude (all turns)
        self.tokens_out = 0    # tokens Claude wrote (including thinking)

    # ---- trace helper ----
    def log(self, agent, action, summary):
        self.trace.append({"step": len(self.trace) + 1, "agent": agent, "action": action,
                           "summary": summary, "round": max(self.round, 1)})
        if self.verbose:
            print(f"  [trace] {agent:9} {action:8} r{max(self.round, 1)}  {summary}")

    # ---- run one tool call that Claude asked for ----
    def run_tool(self, name, args):
        w = self.world
        if name == "get_destination_rules":
            return w.destination_rules(args["city"])
        if name == "list_transport":
            return w.list_transport(args["city"], args.get("direction"), args.get("date"))
        if name == "list_hotels":
            return w.list_hotels(args["city"], args.get("max_steps"))
        if name == "list_activities":
            return w.list_activities(args["city"], args.get("date"), args.get("category"), args.get("max_steps"))
        if name == "price_plan":
            return price_plan(self.scenario, args["plan"], args.get("relaxes"))
        if name == "submit_plan":
            return self.submit(args["plan"])
        raise ValueError(f"unknown tool {name}")

    # ---- the validator step: approve or veto ----
    def submit(self, plan):
        self.round += 1
        self.final_plan = plan
        status = plan.get("status")
        dest = plan.get("destination")
        self.log("planner", "propose" if self.round == 1 else "revise",
                 f"תוכנית {status} ליעד {dest}" if status == "feasible"
                 else f"infeasible עם {len(plan.get('alternatives', []))} חלופות")

        result = check_plan(self.scenario, plan)
        if result["ok"]:
            self.approved = True
            total = (result["computed"] or {}).get("total")
            self.log("validator", "approve",
                     "כל האילוצים הקשיחים מתקיימים" + (f", עלות {total}" if total else ""))
            if status == "infeasible":
                self.log("planner", "escalate", plan.get("question_for_human", "")[:150])
            return {"result": "approved", "warnings": result["warnings"],
                    "note": "Done. Reply with a one-line summary and stop calling tools."}

        self.log("validator", "veto", f"{len(result['errors'])} שגיאות: " + " | ".join(result["errors"][:3]))
        left = MAX_ROUNDS - self.round
        if left <= 0:
            return {"result": "rejected", "errors": result["errors"],
                    "note": "No submissions left. Reply with a one-line summary and stop."}
        return {"result": "rejected", "errors": result["errors"], "warnings": result["warnings"],
                "computed": result["computed"], "submissions_left": left,
                "note": "Fix exactly these errors and call submit_plan again."}

    # ---- THE LOOP ----
    def run(self):
        dates = trip_dates(self.scenario)
        first_msg = ("Plan this trip. Scenario:\n" + json.dumps(self.scenario, ensure_ascii=False, indent=1)
                     + f"\n\nTrip dates: {dates[0]} ({weekday(dates[0])}) to {dates[-1]} ({weekday(dates[-1])}).")
        messages = [{"role": "user", "content": first_msg}]

        for turn in range(1, MAX_TURNS + 1):
            # (a) ask Claude what to do next
            extra = {}
            if "haiku" not in MODEL:  # Haiku has no server-side fallback
                # if a safety filter wrongly declines, the API retries on another model by itself
                extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
            with self.client.beta.messages.stream(
                model=MODEL,
                max_tokens=64000,
                system=SYSTEM_PROMPT,
                tools=TOOLS,
                messages=messages,
                output_config={"effort": "high"},
                **extra,
            ) as stream:
                response = stream.get_final_message()

            # cost: add up the tokens of every call
            self.tokens_in += (response.usage.input_tokens or 0) + (response.usage.cache_read_input_tokens or 0) \
                + (response.usage.cache_creation_input_tokens or 0)
            self.tokens_out += response.usage.output_tokens or 0

            # keep Claude's whole answer in the history (text, thinking and tool calls)
            messages.append({"role": "assistant", "content": response.content})
            for block in response.content:
                if block.type == "text" and block.text.strip() and self.verbose:
                    print(f"\n[claude] {block.text.strip()[:400]}")

            if response.stop_reason == "refusal":
                print("Claude declined this request.")
                break
            if response.stop_reason == "max_tokens":
                print("Response hit max_tokens; stopping.")
                break

            # (b) did Claude ask for tools? run them all and collect the results
            tool_calls = [b for b in response.content if b.type == "tool_use"]
            if not tool_calls:
                if self.approved or self.round >= MAX_ROUNDS:
                    break  # finished
                messages.append({"role": "user", "content":
                                 "You have not submitted a plan yet. Call submit_plan with your plan."})
                continue

            results = []
            for call in tool_calls:
                if self.verbose and call.name != "submit_plan":
                    short = {k: v for k, v in call.input.items() if k != "plan"}
                    print(f"  [tool] {call.name}({short})")
                try:
                    out = self.run_tool(call.name, call.input)
                    results.append({"type": "tool_result", "tool_use_id": call.id,
                                    "content": json.dumps(out, ensure_ascii=False)})
                except Exception as e:  # tell Claude what went wrong instead of crashing
                    results.append({"type": "tool_result", "tool_use_id": call.id,
                                    "content": f"Error: {e}", "is_error": True})
            # (c) send all results back in ONE message, then loop
            messages.append({"role": "user", "content": results})

            if self.round >= MAX_ROUNDS and not self.approved:
                break

        return self.final_plan, self.trace, self.approved

    def cost_usd(self):
        p_in, p_out = PRICES.get(MODEL, (0, 0))
        return (self.tokens_in * p_in + self.tokens_out * p_out) / 1_000_000


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python agent.py <path to scenario .json>")
    scenario = load_scenario(sys.argv[1])
    agent = TripAgent(scenario)
    plan, trace, approved = agent.run()

    print("\n===== RESULT =====")
    print("model:", MODEL, "| approved by validator:", approved, "| rounds:", agent.round)
    print(f"tokens: {agent.tokens_in:,} in / {agent.tokens_out:,} out  ->  about ${agent.cost_usd():.3f}")
    if plan:
        print("status:", plan.get("status"), "| destination:", plan.get("destination"),
              "| budget.total:", plan.get("budget", {}).get("total"))
        print(json.dumps(plan, ensure_ascii=False, indent=1)[:3000])
