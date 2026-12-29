"""
test_basics.py  -  tests for the plain Python functions. No AI, no API key, no cost.

    pip install pytest
    pytest test_basics.py
"""
import datetime as dt

from activities_agent import free_hours
from budget import spend
from transport_agent import add_months


# ---- spend: how much money is left ----
def test_spend_updates_the_balance():
    before = {"cost_so_far": 50, "group_left": 1000, "personal_left": {"ran": 500}}
    after = spend(before, {"noa": 100, "ran": 120})
    assert after == {"cost_so_far": 270, "group_left": 780, "personal_left": {"ran": 380}}


def test_spend_does_not_change_the_old_balance():
    before = {"cost_so_far": 0, "group_left": 1000, "personal_left": {"ran": 500}}
    spend(before, {"ran": 100})
    assert before == {"cost_so_far": 0, "group_left": 1000, "personal_left": {"ran": 500}}


# ---- add_months: until when a passport must be valid ----
def test_add_months_regular():
    assert add_months(dt.date(2027, 3, 25), 3) == dt.date(2027, 6, 25)


def test_add_months_into_the_next_year():
    assert add_months(dt.date(2027, 11, 15), 3) == dt.date(2028, 2, 15)


def test_add_months_short_month():
    assert add_months(dt.date(2027, 1, 31), 1) == dt.date(2027, 2, 28)  # there is no February 31


# ---- free_hours: when the group is free on each date ----
class FakeWorld:
    """A tiny world with simple numbers, so a change in the real data can't break the tests."""
    transport = [{"id": "OUT", "mode": "flight", "arrive": "10:00"},
                 {"id": "FLIGHT", "mode": "flight", "depart": "18:00"},
                 {"id": "BUS", "mode": "bus", "depart": "18:00"}]
    rules = {"timing": {"flight_checkin_buffer_min": 180, "bus_buffer_min": 30}}

    def destination_rules(self, city):
        return {"transfer_min": 60}


def hours(return_id):
    scenario = {"trip": {"start_date": "2027-03-14", "end_date": "2027-03-16"}}
    return free_hours(scenario, FakeWorld(), {"destination": "ATH", "outbound": "OUT", "return": return_id})


def test_free_hours_with_a_flight_back():
    assert hours("FLIGHT") == {
        "2027-03-14": [11 * 60, 24 * 60],  # arrives at 10:00 + 1 hour transfer
        "2027-03-15": [0, 24 * 60],        # a full day
        "2027-03-16": [0, 14 * 60],        # leaves at 18:00 - 3 hours at the airport - 1 hour transfer
    }


def test_free_hours_with_a_bus_back():
    assert hours("BUS")["2027-03-16"] == [0, 16 * 60 + 30]  # 18:00 - 30 minutes - 1 hour transfer
