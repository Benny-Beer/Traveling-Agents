"""
trip_plan.py  -  puts the agents' answers together, in the format of trip_plan.json.

validate.py only reads this format, so everyone who runs it needs this file: the
activities agent, and later the main agent. Plain Python, no AI.
"""


def lodging_rooms(rooms):
    """{"noa": "single", "dana": "double_1", ...} -> the list of rooms that validate.py reads."""
    return [{"room_type": room.split("_")[0],
             "traveler_ids": [who for who, their_room in rooms.items() if their_room == room]}
            for room in sorted(set(rooms.values()))]


def build_plan(scenario, transport, hotel, days):
    """One full plan from a transport combo, a hotel option and the days of activities."""
    everyone = [t["id"] for t in scenario["travelers"]]
    start, end = scenario["trip"]["start_date"], scenario["trip"]["end_date"]
    return {
        "scenario_id": scenario["scenario_id"],
        "status": "feasible",
        "destination": transport["destination"],
        "transport": [
            {"transport_id": transport["outbound"], "date": start, "traveler_ids": everyone},
            {"transport_id": transport["return"], "date": end, "traveler_ids": everyone},
        ],
        "lodging": [{"hotel_id": hotel["hotel"], "check_in": start, "check_out": end,
                     "rooms": lodging_rooms(hotel["rooms"])}],
        "documents": [{"doc_id": doc, "traveler_ids": everyone} for doc in transport["documents"]],
        "days": [{"date": date, "items": items} for date, items in days.items()],
    }
