"""Request one compact JSON plan from the configured event LLM gateway."""
import json
import re

from openai import OpenAI


class LLM:
    def __init__(self, base_url: str, model: str, api_key: str, timeout: float = 25,
                 thinking: bool = False, max_tokens: int = 1000, temperature: float = 0.2):
        self.client = OpenAI(base_url=base_url, api_key=api_key, timeout=timeout, max_retries=0)
        self.model, self.thinking, self.timeout = model, thinking, timeout
        self.max_tokens, self.temperature = max_tokens, temperature
        self.last_error: str | None = None
        self.last_usage: dict | None = None

    def ask_json(self, system: str, user: str, schema: dict, timeout: float | None = None) -> dict | None:
        self.last_error = None
        self.last_usage = None
        limit = self.timeout if timeout is None else min(timeout, self.timeout)
        try:
            response = self.client.with_options(timeout=limit).chat.completions.create(
                model=self.model, temperature=self.temperature, max_tokens=self.max_tokens,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                response_format={"type": "json_schema", "json_schema": {"name": "trade_plan", "schema": schema}},
                extra_body={"reasoning_effort": "medium" if self.thinking else "none"},
            )
            if response.usage:
                self.last_usage = {
                    "prompt_tokens": response.usage.prompt_tokens,
                    "completion_tokens": response.usage.completion_tokens,
                    "total_tokens": response.usage.total_tokens,
                }
            choice = response.choices[0]
            answer = parse_json(choice.message.content or "") if choice.finish_reason != "length" else None
            if answer is None:
                self.last_error = f"unusable response (finish={choice.finish_reason})"
            return answer
        except Exception as error:
            # Keep provider response bodies and request headers out of the decision log.
            self.last_error = type(error).__name__
            if status := getattr(error, "status_code", None):
                self.last_error += f" ({status})"
            return None

    def close(self) -> None:
        self.client.close()


def parse_json(text: str) -> dict | None:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    if text.startswith("```") and text.endswith("```"):
        text = text.partition("\n")[2].removesuffix("```").strip()
    try:
        result = json.loads(text)
    except ValueError:
        return None
    return result if isinstance(result, dict) else None
