"""Say in plain words why a model did not answer."""

from __future__ import annotations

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


def is_permanent(exc: Exception) -> bool:
    return isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in _PERMANENT


def describe_failure(exc: Exception, provider_id: str) -> str:
    """One or two sentences for the person. Never repeats text from the provider."""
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
