import logging
import os
import bpy
from .get_models import get_models

no_dep = False
try:
    import g4f
    import g4f.client

    g4f.debug.version_check = False
except ModuleNotFoundError:
    no_dep = True

import logging


def wrap_prompt(prompt):
    wrapped = f"""{prompt} . Don't write code which uses bpy.context.active_object.Make sure to return all code in only one code blocks 
    """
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
    log_path = os.path.join(os.path.dirname(__file__), "data", "g4f_callbacks.log")
    logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s - %(levelname)s - %(message)s",
        filename=log_path,
    )
    logging.getLogger("markdown_it").setLevel(
        logging.WARNING
    )  # Silence Markdown parsing logs
    logging.getLogger("rich").setLevel(logging.WARNING)  # Silence rich internal logs

    return logging.getLogger("G4F_Callback")


def on_model_change(self, context):
    """Callback when the AI model is changed."""
    print(f"DEBUG: Model changed to: {context.scene.ai_models}")

    # Cancel any running operation
    try:
        from .prompt_op import G4F_OT_Callback

        if G4F_OT_Callback.cancel_current_operation():
            print("DEBUG: Cancelled running operation due to model change")
    except Exception as e:
        print(f"DEBUG: Error cancelling operation: {e}")


def create_models():
    models_list = get_models()

    # Find the index of gemini-2.5-pro for the default
    default_index = 0  # Default to first item
    for i, (model_id, _, _) in enumerate(models_list):
        if model_id == "gemini-2.5-pro":
            default_index = i
            break

    bpy.types.Scene.ai_models = bpy.props.EnumProperty(
        name="AI Model",
        description="Select the AI model to use",
        items=models_list,
        default=default_index,
        update=on_model_change,
    )
