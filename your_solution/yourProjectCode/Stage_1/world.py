"""
world.py  -  File 1 of the trip-planning agent.

What this file is:
    The agent's "eyes". It loads the scenario (the travelers and their
    constraints) and the travel world (data/*.json), and exposes small
    lookup functions. In File 3 these functions become TOOLS that Claude
    can call, so the model only ever sees real IDs from the data and
    can't invent a hotel or a flight (no hallucination).

No AI here. Just plain Python reading JSON.

Test it on its own:
    python world.py ../example_scenario.json
"""
import datetime as dt
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATA_DIR = os.path.join(HERE, "..", "..", "..", "instructions_and_data", "data")
DOW = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]  # date.weekday() order


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class World:
    """Everything that exists in the challenge: transport, hotels, activities, rules."""

    def __init__(self, data_dir=DEFAULT_DATA_DIR):
        self.rules = load_json(os.path.join(data_dir, "rules.json"))
        self.transport = load_json(os.path.join(data_dir, "transport.json"))
        self.hotels = load_json(os.path.join(data_dir, "hotels.json"))
        self.activities = load_json(os.path.join(data_dir, "activities.json"))

    # ---- lookup functions (these become the agent's tools) ----

    def destination_rules(self, city):
        """Passport rule, required documents, transfer time, local transport cost."""
        return self.rules["destinations"].get(city)

    def list_transport(self, city, direction=None, date=None):
        """Flights/buses to or from a city. If date is given, only those running that weekday."""
        out = [t for t in self.transport if t["city"] == city]
        if direction:
            out = [t for t in out if t["direction"] == direction]
        if date:
            day = weekday(date)
            out = [t for t in out if day in t["days"]]
        return out

    def list_hotels(self, city, max_steps=None):
        """Hotels in a city. max_steps filters out hotels a traveler can't reach."""
        out = [h for h in self.hotels if h["city"] == city]
        if max_steps is not None:
            out = [h for h in out if h["steps"] <= max_steps]
        return out

    def list_activities(self, city, date=None, category=None, max_steps=None):
        """Activities in a city, optionally only those open on a date, of a category, or reachable."""
        out = [a for a in self.activities if a["city"] == city]
        if date:
            day = weekday(date)
            out = [a for a in out if day in a["days"]]
            # show the real opening hours for that day (Friday is often shorter)
            out = [dict(a, hours_today=hours_for(a, day)) for a in out]
        if category:
            out = [a for a in out if a["category"] == category]
        if max_steps is not None:
            out = [a for a in out if a["steps"] <= max_steps]
        return out


# ---- small helpers ----

def weekday(date_str):
    """'2027-03-14' -> 'sun'"""
    return DOW[dt.date.fromisoformat(date_str).weekday()]


def hours_for(activity, day):
    """Opening hours on a given weekday, taking hours_override into account."""
    o = activity.get("hours_override", {}).get(day)
    return (o[0], o[1]) if o else (activity["open"], activity["close"])


def load_scenario(path):
    return load_json(path)


def trip_dates(scenario):
    """All dates of the trip, first to last, as strings."""
    start = dt.date.fromisoformat(scenario["trip"]["start_date"])
    end = dt.date.fromisoformat(scenario["trip"]["end_date"])
    return [str(start + dt.timedelta(days=k)) for k in range((end - start).days + 1)]


if __name__ == "__main__":
    # Self-test: load a scenario and print what the agent would "see".
    scn_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "example_scenario.json")
    scn = load_scenario(scn_path)
    world = World()

    print(f"Scenario {scn['scenario_id']}: {len(scn['travelers'])} travelers, "
          f"budget {scn['group_budget_ils']} ILS, abroad_only={scn['abroad_only']}")
    dates = trip_dates(scn)
    print("Trip dates:", dates[0], "->", dates[-1], f"({weekday(dates[0])} -> {weekday(dates[-1])})")
    for t in scn["travelers"]:
        print(f"  {t['id']:6} passport {t['passport_expires']}  max_steps={t['max_steps']}  "
              f"diet={t['dietary']}  personal_budget={t['personal_budget_ils']}  wishes={t['wishes']}")

    for city in scn["destinations_allowed"]:
        out = world.list_transport(city, "outbound", dates[0])
        back = world.list_transport(city, "return", dates[-1])
        print(f"\n{city}: {len(out)} outbound on {dates[0]}, {len(back)} return on {dates[-1]}, "
              f"{len(world.list_hotels(city))} hotels, "
              f"{len(world.list_activities(city, dates[1]))} activities open on {dates[1]}")
        print("  rules:", {k: v for k, v in world.destination_rules(city).items() if k != 'passport'})
