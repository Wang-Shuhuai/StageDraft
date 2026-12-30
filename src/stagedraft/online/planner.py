"""A stateless OpenAI-compatible planner. Exactly one input description per request.

The original CLI used max reasoning. Chat Completions support and effort
names vary by provider, so the endpoint default is used unless opted in.
"""
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
from urllib.parse import urlsplit

import requests

from .condition import ORDER, check_metadata

FIELDS = frozenset((*ORDER, "code", "assumption"))
MAX_RESPONSE = 2 * 1024 * 1024


class RetryPlan(Exception):
    """A retryable transport failure or unusable generated plan."""


@dataclass(frozen=True)
class Settings:
    url: str
    model: str
    key: str = field(repr=False)
    reasoning_effort: str | None = None


def settings() -> Settings:
    names = ("PLANNER_BASE_URL", "PLANNER_MODEL", "PLANNER_API_KEY")
    values = [os.getenv(name, "").strip() for name in names]
    if not all(values):
        raise ValueError("Missing planner configuration: " + ", ".join(
            name for name, value in zip(names, values) if not value
        ))
    base, model, key = values
    url = urlsplit(base)
    loopback = url.hostname in ("localhost", "127.0.0.1", "::1")
    if (not url.hostname or url.username is not None or url.password is not None
            or url.query or url.fragment or any(c.isspace() for c in base)
            or not (url.scheme == "https" or (loopback and url.scheme == "http"))):
        raise ValueError("Use an HTTPS planner base URL without credentials or query strings. HTTP is allowed on loopback.")
    effort = os.getenv("STAGEDRAFT_REASONING_EFFORT", "").strip() or None
    if effort and (not re.fullmatch(r"[a-zA-Z][\w-]{0,31}", effort) or effort == key):
        raise ValueError("STAGEDRAFT_REASONING_EFFORT must name an effort supported by the endpoint")
    return Settings(base.rstrip("/") + "/chat/completions", model, key, effort)


def _unique(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("Duplicate key")
    return value


def load_instruction(root: Path):
    instruction = (root / "instructions/stagedraft.en.txt").read_bytes().decode("utf-8")
    schema = json.loads((root / "instructions/plan.schema.json").read_bytes(), object_pairs_hook=_unique)
    if not instruction.strip() or schema.get("type") != "object" or (
        schema.get("additionalProperties") is not False
        or set(schema["required"]) != FIELDS or set(schema["properties"]) != FIELDS
        or any(p["type"] != "string" for p in schema["properties"].values())
    ):
        raise ValueError("Expected the StageDraft five-field planning schema")
    return instruction, schema


def validate(plan, original: str) -> dict:
    if (not isinstance(plan, dict) or set(plan) != FIELDS
            or not all(isinstance(v, str) for v in plan.values())
            or len(plan["code"].strip()) < 4):
        raise RetryPlan("The planner did not return the five required strings")
    stages = {k: plan[k].strip() for k in ORDER}
    try:
        check_metadata({"original": original, "stages": stages})
        for value in plan.values():
            value.encode("utf-8")
    except ValueError:
        raise RetryPlan("Invalid text in planning response") from None
    # The 12–22 word guidance is an instruction. Keep the original validator's limits.
    if any(len(s) < 4 or len(s.split()) > 40 or "<Video" in s
           or re.search(r"[\u4e00-\u9fff]", s) for s in stages.values()):
        raise RetryPlan("Invalid English stage caption")
    return {"code": plan["code"], **stages, "assumption": plan["assumption"]}


def request_plan(prompt: str, *, root: Path, post=None) -> dict:
    """Only our global instruction and the English source enter the user message."""
    if not prompt.strip() or any(x in prompt for x in ("\r", "\n", "<Video 1>")):
        raise ValueError("Expected one original English prompt")
    cfg = settings()
    instruction, schema = load_instruction(root)
    content = instruction + prompt
    body = {
        "model": cfg.model,
        "messages": [{"role": "user", "content": content}],
        "response_format": {"type": "json_schema", "json_schema": {
            "name": "stagedraft", "strict": True, "schema": schema,
        }},
    }
    if cfg.reasoning_effort:
        body["reasoning_effort"] = cfg.reasoning_effort
    headers = {"Authorization": "Bearer " + cfg.key}
    try:
        with (post or requests.post)(cfg.url, json=body, headers=headers, timeout=(15, 600),
                                      stream=True, allow_redirects=False) as response:
            status = response.status_code
            if status in (408, 429) or 500 <= status <= 599:
                raise RetryPlan(f"Temporary planner HTTP {status}")
            if status != 200:
                raise RuntimeError(f"Planner HTTP {status}. Check the endpoint, model and JSON schema support.")
            raw = bytearray()
            for chunk in response.iter_content(65536):
                if len(raw) + len(chunk) > MAX_RESPONSE:
                    raise RetryPlan("Planner response exceeded the configured size limit")
                raw.extend(chunk)
    except requests.RequestException:
        raise RetryPlan("Planner transport error") from None
    try:
        data = json.loads(raw, object_pairs_hook=_unique)
        choice = data["choices"][0]
        if choice["message"].get("refusal") or choice.get("finish_reason") == "content_filter":
            raise RuntimeError("Planner declined the request")
        plan = json.loads(choice["message"]["content"], object_pairs_hook=_unique)
    except (ValueError, TypeError, IndexError, KeyError, AttributeError):
        raise RetryPlan("Malformed structured planning response") from None
    return validate(plan, prompt)
