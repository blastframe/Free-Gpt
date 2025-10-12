import bpy
from bpy.props import EnumProperty
from bpy.types import Operator, Panel
import threading
import asyncio


def get_model_items(self, context):
    """Get available models for the enum property."""
    try:
        # Use the same model source as the main Free GPT panel
        from .get_models import get_models

        models = get_models()
        if models:
            return models
    except:
        pass

    # Fallback models if Free GPT addon isn't available
    return [
        ("gpt-4o-mini", "GPT-4O Mini", "GPT-4O Mini model"),
        ("gpt-4o", "GPT-4O", "GPT-4O model"),
        ("claude-3-haiku", "Claude 3 Haiku", "Claude 3 Haiku model"),
        ("gemini-pro", "Gemini Pro", "Gemini Pro model"),
    ]


def on_text_editor_model_change(self, context):
    """Callback when the text editor model is changed."""
    print(f"DEBUG: Text editor model changed to: {context.scene.text_editor_gpt_model}")

    # Cancel any running operation in the main Free GPT panel
    try:
        from .prompt_op import G4F_OT_Callback

        if G4F_OT_Callback.cancel_current_operation():
            print("DEBUG: Cancelled running operation due to text editor model change")
    except Exception as e:
        print(f"DEBUG: Error cancelling operation: {e}")

    # Also update the main panel model if it exists
    try:
        if hasattr(context.scene, "ai_models"):
            context.scene.ai_models = context.scene.text_editor_gpt_model
            print("DEBUG: Synchronized main panel model")
    except Exception as e:
        print(f"DEBUG: Error synchronizing models: {e}")


class TEXT_OT_send_to_gpt(Operator):
    """Send text document content to GPT model"""

    bl_idname = "text.send_to_gpt"
    bl_label = "Send to GPT"
    bl_description = "Send the active text document content to the selected GPT model"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        """Check if there's an active text document."""
        return (
            context.space_data.type == "TEXT_EDITOR"
            and context.space_data.text is not None
        )

    def execute(self, context):
        """Execute the send operation."""
        text_block = context.space_data.text
        if not text_block:
            self.report({"ERROR"}, "No active text document")
            return {"CANCELLED"}

        content = text_block.as_string()
        if not content.strip():
            self.report({"ERROR"}, "Text document is empty")
            return {"CANCELLED"}

        # Use the same model property as the main Free GPT panel
        selected_model = context.scene.text_editor_gpt_model

        # Try to use the Free GPT addon if available
        try:
            if hasattr(bpy.ops, "g4f") and hasattr(bpy.ops.g4f, "callback"):
                # Set the model in the Free GPT addon to match our selection
                if hasattr(context.scene, "ai_models"):
                    context.scene.ai_models = selected_model

                # Set the prompt and execute
                context.scene.g4f_chat_input = content
                bpy.ops.g4f.callback()
                self.report({"INFO"}, f"Sent text to {selected_model}")
                return {"FINISHED"}
        except Exception as e:
            pass

        # Fallback: Create a new text document with the response
        self.send_to_gpt_fallback(content, selected_model, context)
        return {"FINISHED"}

    def send_to_gpt_fallback(self, content, model, context):
        """Fallback method when Free GPT addon is not available."""
        # Create a new text document with the prompt
        response_text = bpy.data.texts.new(f"GPT_Response_{model}")
        response_text.write(
            f"# Sent to {model}:\n\n{content}\n\n# Response will appear here when Free GPT addon is available..."
        )

        # Open the response text in a new text editor
        for area in context.screen.areas:
            if area.type == "TEXT_EDITOR":
                for space in area.spaces:
                    if space.type == "TEXT_EDITOR":
                        context.space_data.show_word_wrap = True
                        space.text = response_text
                        break
                break

        self.report({"INFO"}, f"Created response document for {model}")


class TEXT_PT_gpt_panel(Panel):
    """GPT integration panel for text editor."""

    bl_label = "GPT Integration"
    bl_idname = "TEXT_PT_gpt_panel"
    bl_space_type = "TEXT_EDITOR"
    bl_region_type = "UI"
    bl_category = "Text"

    def draw(self, context):
        layout = self.layout

        row = layout.row()
        row.prop(context.scene, "text_editor_gpt_model", text="Model")

        row = layout.row()
        row.operator("text.send_to_gpt", text="Send to GPT", icon="EVENT_UP_ARROW")

        # Show current text info
        if context.space_data.text:
            text = context.space_data.text
            layout.separator()
            box = layout.box()
            box.label(text=f"Document: {text.name}")
            lines = len(text.as_string().split("\n"))
            chars = len(text.as_string())
            box.label(text=f"Lines: {lines}, Characters: {chars}")


def draw_text_header(self, context):
    """Draw the model selector and send button in the text editor header."""
    if context.space_data.type == "TEXT_EDITOR" and context.space_data.text:
        layout = self.layout

        # Add separator
        layout.separator_spacer()

        # Model selector
        row = layout.row(align=True)
        row.prop(context.scene, "text_editor_gpt_model", text="")

        # Send button
        row.operator("text.send_to_gpt", text="", icon="EVENT_UP_ARROW")


def register():
    """Register the addon components."""
    # Add model selection property to scene
    from bpy.props import EnumProperty

    bpy.types.Scene.text_editor_gpt_model = EnumProperty(
        name="GPT Model",
        description="Select the GPT model to use",
        items=get_model_items,
        default=0,
        update=on_text_editor_model_change,
    )

    # Add to text editor header
    bpy.types.TEXT_HT_header.append(draw_text_header)


def unregister():
    """Unregister the addon components."""
    # Remove from text editor header
    if hasattr(bpy.types.TEXT_HT_header, "remove"):
        try:
            bpy.types.TEXT_HT_header.remove(draw_text_header)
        except:
            pass

    # Remove scene property
    if hasattr(bpy.types.Scene, "text_editor_gpt_model"):
        del bpy.types.Scene.text_editor_gpt_model


if __name__ == "__main__":
    register()
