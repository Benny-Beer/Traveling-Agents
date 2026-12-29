"""
constants.py  -  the values that stages 3 and 4 share, and the limits of the search and the repairs.

A value that belongs to one file only (a path, a schema, a tool) stays in that file.
"""
# ---- the group ----
# the one who reads the explanations, and decides when no plan is possible
ORGANIZER = "noa"          # the id in the scenario
ORGANIZER_NAME = "Noa"     # in the prompts
ORGANIZER_HEBREW = "נועה"  # in the log

# ---- wishes, as they are written in the scenarios ----
QUIET = "שקט"  # a wish about the hotel
WISH_CATEGORY = {"טבע": "nature", "חיי לילה": "nightlife"}  # wishes that an activity can meet

# ---- constraints that the organizer may relax, and their names in Hebrew ----
RELAX_LABELS = {"budget": "חריגה מהתקציב", "passport": "דרכון שלא בתוקף מספיק זמן", "abroad_only": 'היעד לא בחו"ל'}

# ---- limits ----
MAX_TURNS = 10   # calls to Claude in one run of an agent. A safety net, if the loop runs away
BATCH = 3        # how many options the hotels and activities agents get at a time
MAX_FIXES = 2    # how many times the activities agent may fix activities that cost too much
MAX_ROUNDS = 3   # how many times the checker checks a plan. validate.py fails a trace with more
