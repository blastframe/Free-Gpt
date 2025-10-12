import json
import os
from typing import List, Tuple, Optional
import time

from .Settings import JSON_PATH

# Cache configuration
CACHE_DURATION = 86400  # 24 hours in seconds
_model_cache: Optional[List[Tuple[str, str, str]]] = None
_cache_timestamp: float = 0

# Curated list of latest/best models only - optimized for performance
CURATED_MODELS = {
    # ChatGPT models (latest)
    "gpt-4o": "GPT-4o (Latest ChatGPT)",
    "gpt-4o-mini": "GPT-4o Mini (Fast ChatGPT)",
    "o1": "o1 (Advanced Reasoning)",
    "o1-mini": "o1 Mini (Fast Reasoning)",
    
    # Llama models (latest)
    "llama-3.1-70b": "Llama 3.1 70B",
    "llama-3.2-70b": "Llama 3.2 70B", 
    "llama-3.3-70b": "Llama 3.3 70B",
    
    # Mistral models (latest)
    "mistral-7b": "Mistral 7B",
    "mistral-nemo": "Mistral Nemo",
    
    # Phi models (latest)
    "phi-4": "Phi-4 (Microsoft)",
    
    # WizardLM models (latest)
    "wizardlm-2-7b": "WizardLM 2 7B",
    
    # Gemini models (latest)
    "gemini-2.0": "Gemini 2.0",
    "gemini-2.0-flash": "Gemini 2.0 Flash",
    "models/gemini-2.5-pro-preview-03-25": "Gemini 2.5 Pro",
    
    # Gemma models (latest)
    "gemma-2b": "Gemma 2B",
    "gemma-2-9b": "Gemma 2 9B",
    "gemma-2-27b": "Gemma 2 27B",
    
    # Command models (latest)
    "command-r": "Command R",
    "command-r-plus": "Command R Plus",
    
    # Qwen models (latest)
    "qwen-2.5": "Qwen 2.5",
    "qwen-2.5-7b": "Qwen 2.5 7B", 
    "qwen-2.5-72b": "Qwen 2.5 72B",
    
    # DeepSeek models (latest)
    "deepseek-v3": "DeepSeek V3",
    "deepseek-r1": "DeepSeek R1",
    "deepseek-r1-distill-qwen-1.5b": "DeepSeek R1 Distill",
    
    # Janus models (latest)
    "janus-pro-7b": "Janus Pro 7B",
    
    # Grok models (latest)
    "grok-2": "Grok 2",
    "grok-3": "Grok 3",
    
    # Nemotron models (latest)
    "nemotron-70b": "Nemotron 70B",
    
    # Dolphin models (latest)
    "dolphin-2.6": "Dolphin 2.6",
    "dolphin-2.9": "Dolphin 2.9",
}

# Map legacy model names to their current equivalents
MODEL_ALIASES = {
    "gemini-2.5-pro": "models/gemini-2.5-pro-preview-03-25",
    "gemini-pro": "gemini-2.0",
}


def _is_cache_valid() -> bool:
    """Check if the current cache is still valid based on timestamp."""
    return (
        _model_cache is not None 
        and time.time() - _cache_timestamp < CACHE_DURATION
    )


def _load_persisted_cache() -> Optional[List[Tuple[str, str, str]]]:
    """Load cached models from the JSON file if it exists and is recent."""
    if not os.path.exists(JSON_PATH):
        return None
        
    try:
        with open(JSON_PATH, "r") as f:
            data = json.load(f)
            
        # Check if cache data exists and has a recent timestamp
        cache_data = data.get("model_cache")
        cache_time = data.get("cache_timestamp", 0)
        
        if (
            cache_data is not None
            and time.time() - cache_time < CACHE_DURATION
        ):
            return [(m["id"], m["name"], m["desc"]) for m in cache_data]
            
    except Exception:
        pass
        
    return None


def _save_cache_to_file(models: List[Tuple[str, str, str]]) -> None:
    """Save the current model cache to the JSON file."""
    try:
        # Load existing data or create new structure
        data = {}
        if os.path.exists(JSON_PATH):
            with open(JSON_PATH, "r") as f:
                data = json.load(f)
        
        # Update cache data
        data["model_cache"] = [
            {"id": m[0], "name": m[1], "desc": m[2]} for m in models
        ]
        data["cache_timestamp"] = time.time()
        
        # Write back to file
        with open(JSON_PATH, "w") as f:
            json.dump(data, f, indent=2)
            
    except Exception:
        pass  # Silent failure - cache is optional


def get_models() -> List[Tuple[str, str, str]]:
    """
    Get a curated list of the latest AI models with caching.
    
    This function returns a cached list of models to avoid slow web requests.
    The cache is valid for 24 hours and persists across Blender sessions.
    
    Returns:
        A list of tuples (id, name, description) for use with EnumProperty.
    """
    global _model_cache, _cache_timestamp
    
    # Return cached models if available and valid
    if _is_cache_valid():
        return _model_cache
    
    # Try to load from persisted cache first
    persisted_cache = _load_persisted_cache()
    if persisted_cache is not None:
        _model_cache = persisted_cache
        _cache_timestamp = time.time()
        return _model_cache
    
    # Build fresh model list from curated models
    print("Building fresh model list (cached for 24 hours)...")
    
    # Get deprecated models from config to filter out
    deprecated_models = set()
    if os.path.exists(JSON_PATH):
        try:
            with open(JSON_PATH, "r") as f:
                data = json.load(f)
            deprecated_models = set(data.get("deprecated", []))
        except Exception:
            pass
    
    # Build model list from curated models
    models = []
    for model_id, display_name in CURATED_MODELS.items():
        # Apply aliases
        canonical_id = MODEL_ALIASES.get(model_id, model_id)
        
        # Skip deprecated models
        if canonical_id in deprecated_models:
            continue
            
        # Add to list
        models.append((canonical_id, display_name, display_name))
    
    # Sort alphabetically by display name
    models.sort(key=lambda x: x[1])
    
    # Set default to Gemini 2.5 Pro if available
    gemini_model = None
    other_models = []
    
    for model in models:
        if "Gemini 2.5 Pro" in model[1]:
            gemini_model = model
        else:
            other_models.append(model)
    
    # Put Gemini 2.5 Pro first if found
    if gemini_model:
        models = [gemini_model] + other_models
    
    # Update cache
    _model_cache = models
    _cache_timestamp = time.time()
    
    # Persist cache to file
    _save_cache_to_file(models)
    
    print(f"Loaded {len(models)} curated models")
    return models