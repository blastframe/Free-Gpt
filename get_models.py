import json
import os
from .Settings import JSON_PATH
from typing import List, Tuple

no_dep = False
try:
    import g4f
except ModuleNotFoundError:
    no_dep = True


def get_models() -> List[Tuple[str, str, str]]:
    """Get a list of available models.

    Returns:
        List[Tuple[str, str, str]]: A list of tuples where each tuple contains the model name repeated three times.
    """
    file_path = JSON_PATH
    available_models = []
    deprecated_models = set()

    # Get supported models from g4f if available
    g4f_supported_models = set()
    if not no_dep:
        try:
            # Get models that g4f actually supports
            g4f_supported_models = set(g4f.models._all_models)

            # Also check ModelUtils.convert for additional validation
            if hasattr(g4f.models, "ModelUtils") and hasattr(
                g4f.models.ModelUtils, "convert"
            ):
                converter_models = set(g4f.models.ModelUtils.convert.keys())
                g4f_supported_models.update(converter_models)

        except Exception:
            pass  # Silently continue if g4f model detection fails

    # Load configuration
    if os.path.exists(file_path):
        try:
            with open(file_path, "r") as file:
                data = json.load(file)
            deprecated_models = set(data.get("deprecated", []))

            # Use active models from config, only include if supported by g4f
            config_models = data.get("active", [])
            if config_models:
                for model in config_models:
                    if model not in deprecated_models:
                        # Only include models that g4f actually supports
                        if (
                            not g4f_supported_models
                            or model in g4f_supported_models
                            or no_dep
                        ):
                            available_models.append((model, model, model))
                        # Silently skip unsupported models
        except Exception:
            pass  # Silently continue if config reading fails

    # If no models from config, use fallback models that we know work
    if not available_models:
        fallback_models = [
            "gpt-4o",
            "gpt-4o-mini",
            "claude-3.5-sonnet",
            "gemini-1.5-pro",
            "o1-mini",
        ]

        for model in fallback_models:
            # Only add fallback if we know it's supported or can't check
            if not g4f_supported_models or model in g4f_supported_models or no_dep:
                available_models.append((model, model, model))

    # Sort the models alphabetically
    available_models.sort(key=lambda x: x[0].lower())

    return available_models
