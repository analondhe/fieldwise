"""Claude prices, for the cost of each call (ADR 0023).

OpenRouter reports what each call cost, so only Claude needs a table. Prices are USD per
million tokens, (input, output), from Anthropic's published pricing (2026-11). A model not
listed here gets no cost (None), never a guessed 0.
"""

PER_MILLION = 1_000_000

# Model ID prefix -> (input, output) USD per million tokens.
CLAUDE_PRICES: dict[str, tuple[float, float]] = {
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
    "claude-haiku-5-5": (0.10, 0.50),
}
# Claude Haiku 5.5 has a second rate card for prompts over 100K tokens.
HAIKU_LONG_PROMPT_TOKENS = 100_000
HAIKU_LONG_PROMPT_PRICE = (0.50, 2.50)


def claude_cost(model: str, input_tokens: int, output_tokens: int) -> float | None:
    price = next((p for prefix, p in CLAUDE_PRICES.items() if model.startswith(prefix)), None)
    if price is None:
        return None
    if model.startswith("claude-haiku-5-5") and input_tokens > HAIKU_LONG_PROMPT_TOKENS:
        price = HAIKU_LONG_PROMPT_PRICE
    return (input_tokens * price[0] + output_tokens * price[1]) / PER_MILLION
