import json
import os
import re
import urllib.request
from typing import List, Tuple

from .Settings import JSON_PATH

# Map legacy model names to their current equivalents.
# Some model identifiers change over time; mapping them here prevents
# hard‑coded names from silently failing when the underlying provider
# renames a model.
MODEL_ALIASES = {
    # Older gemini pro model has been replaced by the preview model.
    "gemini-2.5-pro": "models/gemini-2.5-pro-preview-03-25",
}

# Additional models that are not yet part of g4f.models._all_models.  These are
# manually curated from the g4f documentation page and include newer
# ChatGPT‑5 and Claude models.  If g4f later exposes these models
# natively, they will be de‑duplicated automatically.
EXTRA_MODELS = [
    "gpt-5",            # ChatGPT 5 (general)
    "gpt-5-turbo",      # ChatGPT 5 Turbo variant
    "claude-3-sonnet",  # Anthropic Claude 3 Sonnet
    "claude-3-haiku",   # Anthropic Claude 3 Haiku
    "claude-3-opus",    # Anthropic Claude 3 Opus
]

def _fetch_models_from_docs() -> List[str]:
    """
    Fetch available model identifiers from the g4f documentation page.

    The documentation lists models using a ``models/<name>`` prefix.  This
    function downloads the page and extracts the model names using a simple
    regular expression.  In case of any failure (for example, no internet
    connection), an empty list is returned.
    """
    url = "https://g4f.dev/docs/providers-and-models"
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        # Extract everything following "models/" up to the next whitespace or quote.
        matches = re.findall(r"models/([a-zA-Z0-9_.\\-]+)", html)
        # Deduplicate while preserving order
        seen = set()
        result = []
        for m in matches:
            if m not in seen:
                seen.add(m)
                result.append(m)
        return result
    except Exception:
        # On network or parsing failure, silently fall back to an empty list.
        return []


def get_models() -> List[Tuple[str, str, str]]:
    """
    Build a list of available model tuples (id, name, description).

    The base list is sourced from g4f.models._all_models if that module is
    available.  It is combined with a set of extra models sourced from the
    g4f documentation and some manually curated names.  Models listed in the
    ``deprecated`` array of the JSON configuration file are removed.  Any
    aliases defined in MODEL_ALIASES are resolved to their canonical names.

    Returns:
        A list of triples suitable for use with Blender's EnumProperty.
    """
    deprecated_models = set()
    if os.path.exists(JSON_PATH):
        try:
            with open(JSON_PATH, "r") as f:
                data = json.load(f)
            deprecated_models = set(data.get("deprecated", []))
        except Exception:
            # If the JSON config cannot be read, treat it as empty.
            deprecated_models = set()

    base_models: List[str] = []
    # Attempt to import g4f to retrieve its internal model registry.  Guarded by
    # a try/except so the add‑on still functions when g4f is not installed.
    try:
        import g4f  # type: ignore
        # Disable automatic version checks to avoid network calls.
        g4f.debug.version_check = False  # type: ignore
        base_models = [
            model
            for model in getattr(g4f.models, "_all_models", [])
            if model not in deprecated_models
        ]
    except Exception:
        base_models = []

    # Fetch models from the documentation as a fallback/augmentation.
    docs_models = _fetch_models_from_docs()

    # Merge base, docs and extra lists, apply aliases and remove deprecated items.
    combined: List[str] = []
    for model in base_models + docs_models + EXTRA_MODELS:
        # Resolve alias if one exists.
        canonical = MODEL_ALIASES.get(model, model)
        if canonical in deprecated_models:
            continue
        if canonical not in combined:
            combined.append(canonical)

    # Create triplets (identifier, name, description).  Use the model id for all
    # three values because the UI only shows the name once.
    return [(m, m, m) for m in combined]

