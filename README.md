

https://github.com/user-attachments/assets/2bc48021-27c7-4fdf-9ba3-40f1b142373b

# A team of agents that plans a group trip

We built a team of five agents that plans a trip for five friends: transport, hotels, activities, a checker, and a travel agent that manages them all.
If no trip can meet every rule, the team offers full alternatives and asks Noa, the organizer, to decide.

**Tool and model:** Python with the Anthropic API, model `claude-haiku-5-5`.

## How to run

1. `pip install -r your_solution/yourProjectCode/requirements.txt`
2. In `your_solution/yourProjectCode`, copy `.env.example` to a new file called `.env`, and put your API key in it.
3. `cd your_solution/yourProjectCode/stage_4`
4. `python run.py s1` (or `s2`, `s3`, `s4`)

The plan and the log of the run are saved in `your_solution/outputs`.

Two options make a run cheaper:

- `python run.py s1 --resume` continues a search that stopped in the middle.
- `python run.py s1 --saved` skips the search and uses the last one.

## How to run the tests

The tests don't call Claude, so they need no API key and cost nothing. GitHub also runs them on every push.

1. `cd your_solution/yourProjectCode`
2. `pytest stage_3 stage_4`

## See the results

Open `your_solution/yourProjectCode/trip_viewer.html` in a browser, and drag into it `trip_plan_s1.json` and `trace_s1.json` from `your_solution/outputs`.
It shows the trip day by day, the explanations, and what each agent did. You can drag in all the scenarios together.

## How the team searches

The hotels agent and the activities agent get 3 options at a time. The best option of each destination goes first, so no destination is missed.

- **Transport:** more time at the destination, then a lower price.
- **Hotels:** a quiet hotel if someone asked for quiet, then more time, then a lower price.

If none of them leads to a valid plan, the team checks the next 3. From the valid plans, the travel agent chooses the one with fewer missed wishes, then more hours together, then a lower price.

## How the team fixes mistakes

The checker checks up to 3 times. A wrong explanation is written again. A trip that breaks a rule gets other activities, or is replaced by another plan.
If there is still a mistake after 3 checks, Noa decides.
