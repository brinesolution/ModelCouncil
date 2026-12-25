"""Say in plain words why a model did not answer."""

from __future__ import annotations

import re

import httpx

# Asking again cannot fix these: bad request, bad key, no credit, no access, no such model.
_PERMANENT = {400, 401, 402, 403, 404}

_DEEPSEEK = {
    401: "DeepSeek refused the API key. Check DEEPSEEK_API_KEY in the .env file.",
    402: "Your DeepSeek account is out of credit. Add credit on the DeepSeek website, "
    "or pick a model on this computer.",
    403: "DeepSeek refused the API key. Check DEEPSEEK_API_KEY in the .env file.",
    429: "DeepSeek is limiting requests right now. Try again in a minute.",
}

# Services that people add their own key for.
_ADDED = {
    "gemini": {
        "name": "Google Gemini",
        401: "Google refused the API key. Check GEMINI_API_KEY in the .env file.",
        403: "Google does not let this key use Gemini. Open Google AI Studio to see what the "
        "project needs.",
        404: "Google does not offer the model named in GEMINI_MODEL in the .env file.",
        429: "Google is limiting requests right now. Try again in a minute.",
        "day": "Today's free Gemini requests are used up. They come back at midnight Pacific "
        "time, which is 12:30 or 1:30 pm in India. Until then, pick another model.",
    },
    "custom": {
        "name": "The other online service",
        401: "The service refused the API key. Check CUSTOM_API_KEY in the .env file.",
        402: "Your account with this service is out of credit. Add credit there, or pick "
        "another model.",
        403: "The service does not let this key use the model. Check CUSTOM_API_KEY and "
        "CUSTOM_API_MODEL in the .env file.",
        404: "The service did not find the model or the address. Check CUSTOM_API_MODEL and "
        "CUSTOM_API_URL in the .env file.",
        429: "The service is limiting requests right now. Try again in a minute.",
        "day": "Today's requests to this service are used up. Try again tomorrow, or pick "
        "another model.",
    },
}


def daily_limit_reached(response: httpx.Response) -> bool:
    """Services use 429 for the minute and for the day, and only the text differs."""
    return response.status_code == 429 and bool(
        re.search(r"per[ _-]?day", response.text, re.IGNORECASE)
    )


def is_permanent(exc: Exception) -> bool:
    return isinstance(exc, httpx.HTTPStatusError) and (
        exc.response.status_code in _PERMANENT or daily_limit_reached(exc.response)
    )


def _describe_added(exc: Exception, words: dict) -> str | None:
    name = words["name"]
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        if daily_limit_reached(exc.response):
            return words["day"]
        if "API_KEY_INVALID" in exc.response.text:
            status = 401  # Google answers 400 to a wrong key
        return words.get(
            status, f"{name} could not answer (error {status}). Try again in a few minutes."
        )
    if isinstance(exc, httpx.TimeoutException):
        return f"{name} took too long to answer. Try again in a few minutes."
    if isinstance(exc, httpx.RequestError):
        return f"{name} could not be reached. Check the internet connection."
    return None


def describe_failure(exc: Exception, provider_id: str) -> str:
    """One or two sentences for the person. Never repeats text from the provider."""
    if provider_id in _ADDED:
        described = _describe_added(exc, _ADDED[provider_id])
        if described is not None:
            return described
    local = provider_id == "ollama"
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        if local:
            if status == 404:
                return "This model is not installed in Ollama."
            return (
                "Ollama could not run this model. It may need more memory than is free now. "
                "Try a smaller model."
            )
        if status in _DEEPSEEK:
            return _DEEPSEEK[status]
        return f"DeepSeek could not answer (error {status}). Try again in a few minutes."
    if isinstance(exc, httpx.TimeoutException):
        return (
            "The local model took too long to answer. Try a smaller model or fewer people."
            if local
            else "DeepSeek took too long to answer. Try again in a few minutes."
        )
    if isinstance(exc, httpx.RequestError):
        return (
            "Ollama is not running. Start it and try again."
            if local
            else "DeepSeek could not be reached. Check the internet connection."
        )
    if isinstance(exc, ValueError) and str(exc).startswith(("the model gave", "product reading")):
        return f"The model's answers could not be used: {exc}."
    return "The model's answers could not be used."
