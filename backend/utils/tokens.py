"""
utils/tokens.py
================
Token counting and cost calculation utilities.

Used by all agents and functions to track LLM usage accurately
and return cost breakdowns in API responses.
"""

import tiktoken
from config.settings import PRICING, MODEL_NAME


def count_tokens(text: str, model: str = MODEL_NAME) -> int:
    """
    Count tokens using the same tokeniser OpenAI uses.
    Falls back to cl100k_base if the model name is not recognised.

    Used as a fallback when the API does not return token usage
    in response_metadata (which occasionally happens).
    """
    try:
        enc = tiktoken.encoding_for_model(model)
    except KeyError:
        enc = tiktoken.get_encoding("cl100k_base")
    return len(enc.encode(text))


def calculate_cost(input_tokens: int, output_tokens: int,
                   model: str = MODEL_NAME) -> float:
    """
    Return exact USD cost from token counts.
    Rounds to 6 decimal places for small calls that cost fractions of a cent.
    """
    p = PRICING.get(model, PRICING[MODEL_NAME])
    return round(
        (input_tokens  * p["input"]  / 1000) +
        (output_tokens * p["output"] / 1000),
        6
    )


def cost_breakdown(input_tokens: int, output_tokens: int,
                   model: str = MODEL_NAME) -> dict:
    """
    Return a full cost breakdown dict suitable for API responses.
    """
    p = PRICING.get(model, PRICING[MODEL_NAME])
    return {
        "usd":          calculate_cost(input_tokens, output_tokens, model),
        "input_cost":   round(input_tokens  * p["input"]  / 1000, 6),
        "output_cost":  round(output_tokens * p["output"] / 1000, 6),
        "input_tokens": input_tokens,
        "output_tokens":output_tokens,
        "total_tokens": input_tokens + output_tokens,
    }
