"""
checker_exam.py  -  an exam for the checker, where we know the right answers.

checker_exam.json holds the real s3 plan from stage 1, with its 6 explanations
(failures 1, 5 and 6 in the failure log), and 4 more that we added: two wrong
comparisons and a wrong name for a number, like in stage 4, and an opinion, which
is not a mistake.
"mistakes" says which explanations are wrong.
A good checker finds them all, and doesn't reject the other explanations.
"""
import os

from base_agent import HERE
from checker_agent import explanation_text
from world import load_json


def load_exam():
    return load_json(os.path.join(HERE, "checker_exam.json"))


def grade(exam, answer):
    """What the checker got wrong. An empty list means a perfect exam."""
    results = []
    for number, explanation in enumerate(exam["plan"]["tradeoffs"], 1):
        text = explanation_text(explanation)
        fields = [explanation[field] for field in ("issue", "decision", "reason")]
        found_by = sorted({p["found_by"] for p in answer["problems"] if p["type"] == "must_fix"
                           and p["quote"] and (p["quote"] in text or any(f in p["quote"] for f in fields))})
        mistake = exam["mistakes"].get(str(number))
        print(f"  explanation {number}: {'WRONG' if mistake else 'true '} | "
              f"rejected by: {', '.join(found_by) or 'nobody'}")
        if mistake and not found_by:
            results.append(f"explanation {number}: missed the mistake ({mistake})")
        if found_by and not mistake:
            results.append(f"explanation {number}: rejected, but it is true")
    return results
