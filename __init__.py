bl_info = {
    "name": "Free Gpt",
    "blender": (4, 2, 0),
    "category": "Object",
    "author": "haseebahmed295, blastframe",
    "version": (1, 3, 5),
    "location": "3D View > UI > Free Gpt",
    "description": "Automate Blender using GPT without an API key.",
    "warning": "",
    "wiki_url": "",
    "tracker_url": "",
}

if "bpy" in locals():
    import importlib

    importlib.reload(bpy)
    importlib.reload(utils)
    importlib.reload(dependencies)
    importlib.reload(ui_op)
    importlib.reload(interface)
    importlib.reload(prompt_op)
    importlib.reload(text_editor_gpt)

from .utils import create_models
from .dependencies import Module_Updater
from .ui_op import G4F_OT_ClearChat, G4F_OT_ShowCode, G4T_Del_Message
from .interface import Chat_PT_history, G4f_PT_main
from .prompt_op import G4F_OT_Callback, G4F_OT_Cancel, G4F_TEST_OT_TestModels
from .text_editor_gpt import TEXT_OT_send_to_gpt, TEXT_PT_gpt_panel
import bpy

no_dep = False
try:
    import g4f
except ModuleNotFoundError:
    no_dep = True


def check_and_install_dependencies():
    """Check if all required dependencies are available and install if missing"""
    missing_deps = []

    # Check core dependencies
    try:
        import g4f
    except ImportError:
        missing_deps.append("g4f")

    try:
        import rich
    except ImportError:
        missing_deps.append("rich")

    # Additional checks for specific modules
    try:
        import nest_asyncio
    except ImportError:
        missing_deps.append("nest_asyncio")

    try:
        import aiohttp
    except ImportError:
        missing_deps.append("aiohttp")

    # If dependencies are missing, trigger installation
    if missing_deps:
        print(f"Missing dependencies: {missing_deps}")
        return False

    return True


class G4FPreferences(bpy.types.AddonPreferences):
    bl_idname = __name__

    def draw(self, context):
        layout = self.layout
        col = layout.column()

        # Check current dependency status
        deps_available = check_and_install_dependencies()

        if no_dep or not deps_available:
            box = col.box()
            box.label(text="⚠️ SETUP REQUIRED", icon="ERROR")
            box.label(text="Dependencies not installed")
            box.label(text="Install dependencies to use this add-on")
            box.separator()
            install_button = box.operator(
                Module_Updater.bl_idname, text="🔄 Install Dependencies"
            )
            install_button.scale_y = 1.5

            # Show what will be installed
            box.separator()
            deps_box = box.box()
            deps_box.label(text="Will install:")
            deps_box.label(text="• g4f (GPT API)")
            deps_box.label(text="• rich (UI formatting)")
            deps_box.label(text="• Additional AI dependencies")
            return

        if bpy.app.online_access:
            try:
                is_update = (
                    g4f.version.utils.current_version
                    != g4f.version.utils.latest_version
                )
            except:
                is_update = False
            if is_update:
                box = col.box()
                box.label(text="🔄 UPDATE AVAILABLE", icon="INFO")
                row = box.row()
                row.label(text="New version available")
                text = (
                    "Update Dependencies"
                    if not Module_Updater.is_working
                    else "Updating..."
                )
                update_button = row.operator(Module_Updater.bl_idname, text=text)
                update_button.scale_y = 1.2
            else:
                success_box = col.box()
                success_box.label(text="✅ ALL READY", icon="CHECKMARK")
                success_box.label(text="Dependencies installed and up to date")

                # Show current versions
                try:
                    version_box = success_box.box()
                    version_box.label(text="Installed versions:")
                    version_box.label(text=f"g4f: {g4f.version.utils.current_version}")
                    import rich

                    version_box.label(text=f"rich: {rich.__version__}")
                except:
                    pass

        else:
            col.label(text="⚠️ No internet connection", icon="DISCONNECT")
            col.label(text="Internet required for AI functionality")


classes = [
    G4FPreferences,
    Chat_PT_history,
    G4f_PT_main,
    G4F_OT_ClearChat,
    G4F_OT_Callback,
    G4F_OT_Cancel,
    G4T_Del_Message,
    G4F_OT_ShowCode,
    Module_Updater,
    G4F_TEST_OT_TestModels,
    TEXT_OT_send_to_gpt,
    TEXT_PT_gpt_panel,
]


def register():
    # Check dependencies on registration
    deps_available = check_and_install_dependencies()

    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.g4f_chat_history = bpy.props.CollectionProperty(
        type=bpy.types.PropertyGroup
    )
    create_models()
    bpy.types.Scene.g4f_chat_input = bpy.props.StringProperty(
        name="Message",
        description="Enter your Command",
        default="",
    )
    bpy.types.Scene.g4f_progress = bpy.props.FloatProperty(
        name="Generation Progress",
        description="Progress of the AI generation task",
        default=0.0,
        min=0.0,
        max=1.0,
        subtype="PERCENTAGE",
    )
    bpy.types.PropertyGroup.type = bpy.props.StringProperty()
    bpy.types.PropertyGroup.content = bpy.props.StringProperty()
    bpy.types.Scene.g4f_button_pressed = bpy.props.BoolProperty()

    # Register text editor integration
    from .text_editor_gpt import register as register_text_editor

    register_text_editor()

    # Show dependency installation notice if needed
    if not deps_available:

        def show_deps_message():
            def draw(self, context):
                self.layout.label(text="Free GPT: Dependencies missing!")
                self.layout.label(
                    text="Please install dependencies in addon preferences."
                )
                self.layout.operator(
                    Module_Updater.bl_idname, text="Install Dependencies"
                )

            bpy.context.window_manager.popup_menu(
                draw, title="Free GPT Setup Required", icon="ERROR"
            )

        # Delay the popup to avoid registration timing issues
        bpy.app.timers.register(show_deps_message, first_interval=1.0)


def unregister():
    # Unregister text editor integration first
    from .text_editor_gpt import unregister as unregister_text_editor

    unregister_text_editor()

    for cls in classes:
        bpy.utils.unregister_class(cls)
    del bpy.types.Scene.g4f_progress
    del bpy.types.Scene.g4f_chat_history
    del bpy.types.Scene.g4f_chat_input
    del bpy.types.Scene.g4f_button_pressed


if __name__ == "__main__":
    register()
