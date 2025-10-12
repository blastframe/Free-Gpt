import logging
import os
import sys
import bpy
from .get_models import get_models

no_dep = False
try:
    import g4f  # type: ignore
    import g4f.client  # type: ignore
    # Disable automatic version checks to avoid spurious warnings or delays.
    g4f.debug.version_check = False  # type: ignore
except ModuleNotFoundError:
    no_dep = True

# re-export logging so callers can import directly from utils
import logging  # noqa: E402  (redeclared for backward compatibility)

def wrap_prompt(prompt: str) -> str:
    """
    Wrap the user prompt with additional instructions to guide the AI model.

    This helper ensures that Blender code is returned in a single code block
    and discourages the use of active objects, which can lead to brittle
    scripts.
    """
    wrapped = (
        f"{prompt} . Don't write code which uses bpy.context.active_object."
        "Make sure to return all code in only one code blocks "
    )
    return wrapped


def split_area_to_text_editor(context):
    area = context.area
    for region in area.regions:
        if region.type == "WINDOW":
            with context.temp_override(area=area, region=region):
                # bpy.ops.screen.area_split(direction='VERTICAL', factor=0.5)
                bpy.ops.screen.area_dupli("INVOKE_DEFAULT")
            break

    new_area = context.screen.areas[-1]
    new_area.type = "TEXT_EDITOR"
    return new_area


def append_error_as_comment(code_str, error):
    error_lines = str(error).splitlines()
    commented_error = "\n".join("# " + line for line in error_lines)
    updated_code = code_str + "\n # Code Output:\n" + commented_error
    return updated_code


def stream_response(message, model):
    client = g4f.client.Client()
    response = client.chat.completions.create(
        model=model,
        messages=message,
        stream=True,
    )
    for message in response:
        yield message.choices[0].delta.content


def setup_logger():
    """
    Configure and return a logger for the G4F callback.

    Logs are written both to a file on disk and to the system console so the
    Blender user can monitor progress in the System Console.  Markdown and rich
    loggers are suppressed to reduce noise.
    """
    logger = logging.getLogger("G4F_Callback")
    # If handlers are already configured, simply return the existing logger.
    if logger.handlers:
        return logger

    logger.setLevel(logging.DEBUG)
    # Ensure the directory for the log file exists.
    log_path = os.path.join(os.path.dirname(__file__), "data", "g4f_callbacks.log")
    os.makedirs(os.path.dirname(log_path), exist_ok=True)

    # Create formatter for both handlers.
    formatter = logging.Formatter(
        "%(asctime)s - %(levelname)s - %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
    )

    # File handler
    fh = logging.FileHandler(log_path, mode="a", encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(formatter)
    logger.addHandler(fh)

    # Stream handler to stdout (system console)
    sh = logging.StreamHandler(stream=sys.stdout)
    sh.setLevel(logging.DEBUG)
    sh.setFormatter(formatter)
    logger.addHandler(sh)

    # Silence noisy third‑party loggers.
    logging.getLogger("markdown_it").setLevel(logging.WARNING)
    logging.getLogger("rich").setLevel(logging.WARNING)

    return logger


def create_models():
    bpy.types.Scene.ai_models = bpy.props.EnumProperty(
        name="AI Model",
        description="Select the AI model to use",
        items=get_models(),
    )
