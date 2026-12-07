"""Asks OpenAI for the answer, works out what it cost and keeps the run log.
This is the only module that talks to an AI service.

The key comes from the OPENAI_API_KEY setting (settings.get: an environment variable or .env when
run from source, settings.json in the installed app). It is never written to the run log or anywhere else.
store=False asks OpenAI not to keep the request, because it holds the company's prices.
"""

from __future__ import annotations

import json
import time
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import openai
from openai import OpenAI

from pce.explain import Explanation, Reply

DEFAULT_MODEL = "gpt-6-luna"
COMPARISON_MODEL = "gpt-5.6-luna"
PRICES_USD_PER_MILLION = {
    "gpt-6-luna": (Decimal("0.10"), Decimal("0.50")),
    "gpt-5.6-luna": (Decimal("0.20"), Decimal("1.20")),
}
PRICES_CHECKED = "7 Dec 2026 on developers.openai.com/api/docs/pricing (input, output per million tokens)"
EFFORT = "medium"
MAX_OUTPUT_TOKENS = 16000
TIMEOUT_SECONDS = 120
KEY_TEST_TIMEOUT_SECONDS = 20
KEY_REJECTED = "the API key was not accepted"


def ask_openai(model: str, instructions: str, user_input: str, schema: dict, api_key: str | None = None) -> Reply:
    """One request to the Responses API. The answer must follow the JSON schema (strict mode).
    Errors never escape: they come back as a Reply with no text and the reason in error.
    With no api_key, the OpenAI library reads OPENAI_API_KEY from the environment."""
    start = time.perf_counter()
    try:
        client = OpenAI(api_key=api_key or None, timeout=TIMEOUT_SECONDS, max_retries=2)
        response = client.responses.create(
            model=model,
            instructions=instructions,
            input=user_input,
            text={"format": {"type": "json_schema", "name": "price_change_answer", "strict": True, "schema": schema}},
            reasoning={"effort": EFFORT},
            max_output_tokens=MAX_OUTPUT_TOKENS,
            store=False,
        )
    except openai.OpenAIError as error:
        return Reply(None, model, error=error_text(error), seconds=time.perf_counter() - start)
    return reply_from(response, time.perf_counter() - start)


def check_key(api_key: str, model: str) -> str | None:
    """The pop-up's Test key button: one tiny request that looks up the model with this key. It costs
    nothing and checks both that the key works and that it may use the model. None means it passed,
    otherwise the reason in plain words."""
    if not api_key or not api_key.strip():
        return "paste your API key first"
    try:
        OpenAI(api_key=api_key.strip(), timeout=KEY_TEST_TIMEOUT_SECONDS, max_retries=0).models.retrieve(model)
    except openai.OpenAIError as error:
        return error_text(error)
    return None


def reply_from(response, seconds: float) -> Reply:
    """Turns OpenAI's response into a Reply. A refusal, a cut-off answer or an empty one gives no text."""
    usage = response.usage
    tokens = (usage.input_tokens, usage.output_tokens) if usage else (0, 0)
    refused = any(part.type == "refusal" for item in response.output if item.type == "message"
                  for part in item.content)
    if refused:
        error = "the model declined to answer"
    elif response.status == "incomplete":
        reason = response.incomplete_details.reason if response.incomplete_details else "unknown"
        error = f"the answer was cut off ({reason})"
    elif response.error:
        error = f"the AI service reported an error ({response.error.code})"
    elif not response.output_text:
        error = "the answer was empty"
    else:
        return Reply(response.output_text, response.model, *tokens, seconds=seconds)
    return Reply(None, response.model, *tokens, error=error, seconds=seconds)


def error_text(error: openai.OpenAIError) -> str:
    """A short reason for the user and the log. The service's own message is left out where it could
    show part of the key (a rejected key is echoed back partly masked)."""
    if isinstance(error, openai.AuthenticationError):
        return KEY_REJECTED
    if isinstance(error, openai.PermissionDeniedError):
        return "this API key may not use this model"
    if isinstance(error, openai.NotFoundError):
        return "this model is not available to this API key"
    if isinstance(error, openai.RateLimitError):
        return "rate limit or quota reached (check the usage limits of the OpenAI project)"
    if isinstance(error, openai.BadRequestError):
        return f"the AI service refused the request: {error.message[:300]}"
    if isinstance(error, openai.APITimeoutError):
        return f"no answer within {TIMEOUT_SECONDS} seconds"
    if isinstance(error, openai.APIConnectionError):
        return "could not reach the AI service"
    if isinstance(error, openai.APIStatusError):
        return f"the AI service returned an error ({error.status_code})"
    if "api_key" in str(error):
        return "no API key set (OPENAI_API_KEY)"
    return "the AI service failed"


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> Decimal | None:
    """What one request cost, from the price list above. None for a model that isn't in it.
    The model OpenAI names in its answer can carry a date (gpt-6-luna-2026-11-20), so that counts too."""
    for name, (input_price, output_price) in PRICES_USD_PER_MILLION.items():
        if model == name or model.startswith(name + "-"):
            total = (input_tokens * input_price + output_tokens * output_price) / 1_000_000
            return total.quantize(Decimal("0.000001"))
    return None


def log_run(path: Path, result: Explanation, model_asked: str | None) -> dict:
    """Adds one line to the run log (JSON Lines): the short facts first (product, models, tokens, cost,
    seconds, the checker's findings), then input, the facts sent for this product, and output, the raw
    answer that came back. The instructions are not repeated, prompt_version names the file in
    prompts/. The key is never in it."""
    reply = result.reply
    cost = cost_usd(reply.model, reply.input_tokens, reply.output_tokens) if reply else None
    entry = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "product": result.product,
        "prompt_version": result.prompt_version,
        "model_asked": model_asked,
        "model_answered": reply.model if reply else None,
        "ai_used": result.ai_used,
        "fallback_reason": result.fallback_reason,
        "input_tokens": reply.input_tokens if reply else 0,
        "output_tokens": reply.output_tokens if reply else 0,
        "cost_usd": str(cost) if cost is not None else None,
        "seconds": round(reply.seconds, 2) if reply else 0,
        "themes": len(result.answer.themes),
        "remark_flags": [f"{f.evidence_id} {f.problem}" for f in result.answer.remark_flags],
        "checker_problems": result.problems,
        "input": result.input_text,
        "output": result.raw_answer,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as log:
        log.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry
