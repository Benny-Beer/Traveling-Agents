"""
base_agent.py  -  shared by all the agents: the loop with Claude.

A new agent is a class that inherits from BaseAgent and fills in four things:
    name                 which prompt to read: prompts/<name>.md
    tool_definitions()   what Claude is told about the tools
    run_tool()           the Python that runs when Claude asks for a tool
    output_schema()      the JSON structure of the answer
"""
import json
import os

import anthropic

from constants import MAX_TURNS, ORGANIZER, ORGANIZER_NAME

HERE = os.path.dirname(os.path.abspath(__file__))
TOKENS = {}  # agent name -> [tokens in, tokens out], for the whole run

try:  # optional: read ANTHROPIC_API_KEY from a .env file
    from dotenv import load_dotenv
    load_dotenv()  # a .env in Stage_3 or any folder above it
    load_dotenv(os.path.join(HERE, "..", "Stage_1", ".env"))  # or the one from stage 1
except ImportError:
    pass

MODEL = os.environ.get("TRIP_MODEL", "claude-haiku-5-5")


def load_prompt(name):
    """The agent's instructions, from prompts/<name>.md, with the organizer's name and id filled in."""
    with open(os.path.join(HERE, "prompts", f"{name}.md"), encoding="utf-8") as f:
        text = f.read()
    return text.replace("{organizer}", ORGANIZER_NAME).replace("{organizer_id}", ORGANIZER)


class BaseAgent:
    name = None  # each agent sets its own

    def __init__(self, client=None, verbose=True):
        self.client = client or anthropic.Anthropic()
        self.verbose = verbose
        self.tokens_in = 0
        self.tokens_out = 0

    # ---- each agent fills these in ----
    def tool_definitions(self):
        raise NotImplementedError

    def run_tool(self, name, args):
        raise NotImplementedError

    def output_schema(self):
        raise NotImplementedError

    # ---- the same for everyone ----
    def run(self, task):
        """Send the task (a dict) to Claude, run the tools it asks for, return its JSON answer."""
        messages = [{"role": "user", "content": json.dumps(task, ensure_ascii=False)}]
        tools = self.tool_definitions()  # once: the API doesn't allow a change in the middle of a conversation
        for _ in range(MAX_TURNS):
            response = self.ask_claude(messages, tools)
            if response.stop_reason == "end_turn":  # no more tools: this is the final JSON
                texts = [b.text for b in response.content if b.type == "text"]
                if not texts:
                    raise RuntimeError(f"{self.name}: finished without an answer")
                return json.loads(texts[-1])
            if response.stop_reason != "tool_use":
                raise RuntimeError(f"{self.name}: stopped without an answer ({response.stop_reason})")
            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": self.answer_tool_calls(response)})
        raise RuntimeError(f"{self.name}: no answer after {MAX_TURNS} turns")

    def ask_claude(self, messages, tools):
        """One API call. Also counts the tokens."""
        extra = {}
        if "haiku" not in MODEL:  # Haiku has no server-side fallback
            extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        with self.client.beta.messages.stream(
            model=MODEL,
            max_tokens=32000,
            system=load_prompt(self.name),
            tools=tools,
            messages=messages,
            output_config={"effort": "medium",
                           "format": {"type": "json_schema", "schema": self.output_schema()}},
            **extra,
        ) as stream:
            response = stream.get_final_message()
        usage = response.usage
        tokens_in = (usage.input_tokens + (usage.cache_read_input_tokens or 0)
                     + (usage.cache_creation_input_tokens or 0))
        self.tokens_in += tokens_in
        self.tokens_out += usage.output_tokens
        total = TOKENS.setdefault(self.name, [0, 0])
        total[0] += tokens_in
        total[1] += usage.output_tokens
        return response

    def answer_tool_calls(self, response):
        """Run every tool Claude asked for, and return all the results together."""
        results = []
        for call in response.content:
            if call.type != "tool_use":
                continue
            if self.verbose:
                print(f"  [{self.name}] {call.name}({call.input})")
            try:
                content, is_error = json.dumps(self.run_tool(call.name, call.input), ensure_ascii=False), False
            except Exception as e:  # tell Claude what went wrong instead of crashing
                content, is_error = f"Error: {e}", True
            results.append({"type": "tool_result", "tool_use_id": call.id,
                            "content": content, "is_error": is_error})
        return results
