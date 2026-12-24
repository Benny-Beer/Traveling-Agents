"""
output_format.py  -  shared by the agents that suggest options.

The transport, hotels and activities agents all answer with the same two lists:
    valid       options that meet every hard constraint
    over_limit  options that break something Noa may relax, with the reason
This file describes that structure, and checks an answer against the data.
"""
TEXT = {"type": "string"}
NUMBER = {"type": "number"}
TEXTS = {"type": "array", "items": TEXT}
RELAXES = ["budget", "passport", "abroad_only"]  # what Noa may relax


def obj(properties):
    """A JSON object where every field is required and no other field is allowed."""
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


def options_schema(scenario, own_fields):
    """The schema of the answer. own_fields: the fields only this agent has, e.g. {"outbound": TEXT}."""
    capped = [t["id"] for t in scenario["travelers"] if t["personal_budget_ils"] is not None]
    option = {
        "combo_id": TEXT,
        **own_fields,
        "cost_so_far": NUMBER,
        "group_left": NUMBER,
        "personal_left": obj({who: NUMBER for who in capped}),
        "pros": TEXTS,
        "cons": TEXTS,
    }
    broken = {"relaxes": {"type": "array", "items": {"type": "string", "enum": RELAXES}},
              "reason": TEXT}
    return obj({
        "valid": {"type": "array", "items": obj(option)},
        "over_limit": {"type": "array", "items": obj({**option, **broken})},
    })


def check_options(answer, expected, own_fields):
    """Compare the agent's answer with the options the tool found.

    Returns a list of problems. An empty list means the answer matches the data.
    """
    real_options = {option["combo_id"]: option for option in expected}
    copied = [*own_fields, "cost_so_far", "group_left", "personal_left"]
    problems, seen = [], set()
    for list_name in ("valid", "over_limit"):
        for option in answer[list_name]:
            cid = option["combo_id"]
            if cid not in real_options:
                problems.append(f"{cid}: invented, it is not in the data")
                continue
            if cid in seen:
                problems.append(f"{cid}: appears more than once")
            seen.add(cid)

            real = real_options[cid]
            for field in copied:
                if option[field] != real[field]:
                    problems.append(f"{cid}: {field} is {option[field]}, the data says {real[field]}")

            real_relaxes = sorted(b["relaxes"] for b in real["broken"])
            if (list_name == "over_limit") != bool(real_relaxes):
                problems.append(f"{cid}: is in '{list_name}', but it breaks {real_relaxes or 'nothing'}")
            elif sorted(option.get("relaxes", [])) != real_relaxes:
                problems.append(f"{cid}: relaxes is {option['relaxes']}, the data says {real_relaxes}")
    problems += [f"{cid}: missing from the answer" for cid in real_options if cid not in seen]
    return problems
