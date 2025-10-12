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

    # Load configuration
    if os.path.exists(file_path):
        try:
            with open(file_path, "r") as file:
                data = json.load(file)
            deprecated_models = set(data.get("deprecated", []))

            # Use active models from config if available
            active_models = data.get("active", [])
            if active_models:
                available_models = [
                    (model, model, model)
                    for model in active_models
                    if model not in deprecated_models
                ]
        except Exception as e:
            print(f"Error reading models config: {e}")

    # Fallback to g4f models if no active models or if g4f is available
    if not available_models and not no_dep:
        try:
            g4f_models = [
                (model, model, model)
                for model in g4f.models._all_models
                if model not in deprecated_models
            ]
            # Merge with config models, removing duplicates
            existing_model_names = {model[0] for model in available_models}
            for model_tuple in g4f_models:
                if model_tuple[0] not in existing_model_names:
                    available_models.append(model_tuple)
        except Exception as e:
            print(f"Error getting g4f models: {e}")

    # If still no models, provide basic fallbacks
    if not available_models:
        available_models = [
            ("gpt-4o", "gpt-4o", "gpt-4o"),
            ("gpt-4o-mini", "gpt-4o-mini", "gpt-4o-mini"),
            ("claude-3.5-sonnet", "claude-3.5-sonnet", "claude-3.5-sonnet"),
            ("gemini-pro", "gemini-pro", "gemini-pro"),
        ]

    return available_models
