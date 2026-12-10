"""AI-assisted functions — today, the AI Summary (see CONTEXT.md, ADR-0004).

The provider layer is pyLabKit's (:mod:`labkit.ai`, in ``../pyLabKit``): the
Anthropic and OpenAI providers, presence-gated keys read from the environment and
``~/.config/pytrackinganalysis/.env``, and the cached model lists
(:mod:`labkit.ai.model_catalog`). One request in (report text + figure images), one
page of prose out. What stays here is pyTrack's own: the payload a summary is
written from (:mod:`.payload`), the narrative's Markdown copy (:mod:`.narrative`),
and the prompts, which the experiment types hold.

pyTrack's names for the layer, as its callers have always used them::

    available_providers()          -> the provider classes with a key present
    get_summarizer("anthropic")    -> a ready provider (or AISummaryError)
    build_payload(experiment)      -> the SummaryPayload a summary is written from
"""

from __future__ import annotations

from labkit.ai import (
    PROVIDERS,
    AnthropicProvider,
    OpenAIProvider,
    Provider,
    ProviderError,
    available_providers,
    get_provider,
    load_api_env,
)

from .payload import SummaryPayload, build_payload

#: A summary could not be written (no key, a provider's error, a refusal). Callers
#: say it and carry on: a report is never blocked by it (ADR-0004).
AISummaryError = ProviderError
#: One provider's way of writing an AI Summary.
AISummarizer = Provider
#: A ready provider for a name (``"anthropic"``, ``"openai"``).
get_summarizer = get_provider

__all__ = [
    "AISummarizer",
    "AISummaryError",
    "AnthropicProvider",
    "OpenAIProvider",
    "PROVIDERS",
    "SummaryPayload",
    "available_providers",
    "build_payload",
    "get_summarizer",
    "load_api_env",
]
