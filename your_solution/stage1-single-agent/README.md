# Stage 1: a single group-trip planning agent

One Python agent using Claude (default `claude-haiku-5-5`). It plans only from the data in `instructions_and_data/data` and checks itself with `validate.py`.

## How to run
1. `python -m pip install anthropic python-dotenv`
2. Copy `.env.example` to `.env` and fill in your key.
3. `cd Stage_1`, then `python run.py ../../../instructions_and_data/scenarios/s2.json --no-ask`
4. The results are saved in `your_solution/outputs/`.