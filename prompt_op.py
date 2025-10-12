import os
import json
import re
import traceback
import threading
import asyncio
import bpy
from .dependencies import Module_Updater
from .utils import (
    create_models,
    setup_logger,
    wrap_prompt,
    append_error_as_comment,
    stream_response,
)
from .Settings import code_system_prompt, JSON_PATH, IMAGE_SYSTEM_PROMPT

no_dep = False
try:
    import g4f
    from g4f.client import AsyncClient
    from rich.console import Console
    from rich.live import Live
    from rich.markdown import Markdown
except ModuleNotFoundError:
    no_g4f = True


class G4F_OT_Callback(bpy.types.Operator):
    """Operator to handle AI generation tasks with progress monitoring in Blender."""

    bl_idname = "g4f.callback"
    bl_label = "Callback for Thread"
    bl_description = "Callback Model Operator"

    # Class variable to track the currently running instance
    _current_instance = None

    # --- Initialization ---
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        """Initialize thread-safe progress tracking."""
        self._progress = 0.0  # Thread-safe progress variable (0.0 to 1.0)
        self._progress_lock = threading.Lock()  # Lock for thread-safe progress updates

    # --- Class Methods ---
    @classmethod
    def cancel_current_operation(cls):
        """Cancel the currently running operation if any."""
        if cls._current_instance is not None:
            print("DEBUG: Cancelling current operation due to model change")
            cls._current_instance.is_cancelled = True
            cls._current_instance = None
            return True
        return False

    @classmethod
    def poll(cls, context):
        """Check if the operator can be executed.

        Args:
            context: Blender context.

        Returns:
            bool: True if the operator can run, False otherwise.
        """
        return (
            not context.scene.g4f_button_pressed
            and not Module_Updater.is_working
            and context.scene.g4f_chat_input
        )

    # --- Main Execution Methods ---
    def execute(self, context):
        """Start the AI generation process in a separate thread.

        Args:
            context: Blender context.

        Returns:
            set: {'RUNNING_MODAL'} to indicate modal operation.
        """
        print("DEBUG: Execute method called")

        # Cancel any existing operation
        if self.__class__._current_instance is not None:
            print("DEBUG: Cancelling existing operation before starting new one")
            self.__class__.cancel_current_operation()

        # Set this instance as the current one
        self.__class__._current_instance = self

        # Initialize logging and console
        self.logger = setup_logger()
        self.console = Console()
        self.logger.info("Starting new G4F callback operation")
        self.console.print("[bold cyan]Starting AI generation...[/bold cyan]")
        print("DEBUG: Logger and console initialized")

        # Set up initial state
        print("DEBUG: Setting up initial state")
        context.scene.g4f_button_pressed = True
        with self._progress_lock:
            self._progress = 0.0
        context.scene.g4f_progress = 0.0  # Safe in main thread
        self.is_done = False
        self.code_buffers = []
        self.is_cancelled = False
        self.cancel_done = False
        self.error = None
        self._thread = None
        self._timer = None
        self.is_image_model = False
        print("DEBUG: Initial state set")

        # Get input data
        ai_model = context.scene.ai_models
        chat_input = context.scene.g4f_chat_input
        chat_history = context.scene.g4f_chat_history
        print(
            f"DEBUG: Got input data - Model: {ai_model}, Input: '{chat_input[:50]}...'"
        )

        system_prompt = self.get_system_prompt(ai_model)
        print(f"DEBUG: Got system prompt, length: {len(system_prompt)}")

        # Launch generation thread
        print("DEBUG: About to launch thread")
        self.logger.debug(
            f"Launching thread with model: {ai_model}, input length: {len(chat_input)}"
        )
        self.console.print(f"[cyan]Using model:[/cyan] [italic]{ai_model}[/italic]")

        try:
            self._thread = threading.Thread(
                target=self.generate_g4f_code,
                args=(chat_input, chat_history, ai_model, system_prompt),
            )
            print("DEBUG: Thread created successfully")
            self._thread.start()
            print("DEBUG: Thread started successfully")
        except Exception as e:
            print(f"DEBUG: Error creating/starting thread: {e}")
            return {"CANCELLED"}

        # Set up modal timer
        print("DEBUG: Setting up modal timer")
        try:
            self._timer = context.window_manager.event_timer_add(
                0.01, window=context.window
            )
            print("DEBUG: Timer created successfully")
        except Exception as e:
            print(f"DEBUG: Error creating timer: {e}")
            return {"CANCELLED"}

        self.report({"INFO"}, "Generating... (ESC=Abort)")
        context.window_manager.modal_handler_add(self)
        print("DEBUG: Modal handler added, returning RUNNING_MODAL")
        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        """Handle modal events during generation.

        Args:
            context: Blender context.
            event: The event to process (e.g., 'TIMER', 'ESC').

        Returns:
            set: Status indicating how to proceed ('PASS_THROUGH', 'CANCELLED', 'FINISHED').
        """
        if event.type == "ESC":
            print("DEBUG: ESC key pressed")
            self.logger.info("User requested abort via ESC key")
            self.console.print(
                "[bold red]ESC pressed - Aborting operation...[/bold red]"
            )
            self.report({"INFO"}, "Aborting...")
            self.is_cancelled = True
            return {"PASS_THROUGH"}

        if event.type == "TIMER":
            # Update progress
            with self._progress_lock:
                current_progress = self._progress
                context.scene.g4f_progress = current_progress

            context.area.tag_redraw()  # Redraw UI to reflect progress

            # Check if cancelled
            if self.is_cancelled and self.cancel_done:
                print("DEBUG: Operation cancelled, cleaning up")
                self.cleanup(context)
                return {"CANCELLED"}

            # Check if done
            if self.is_done and not self.is_cancelled:
                print("DEBUG: Operation completed, executing callback")
                self.logger.debug("Operation completed, executing callback")
                self.console.print(
                    "[green]Generation complete, executing callback...[/green]"
                )
                self.callback(context, self.code_buffers, self.is_image_model)
                self.cleanup(context)
                return {"FINISHED"}

            # Check for errors
            if self.error:
                print(f"DEBUG: Error detected in modal: {self.error}")
                self.cleanup(context)
                return {"CANCELLED"}

            # Print progress occasionally for debugging
            if hasattr(self, "_last_debug_progress"):
                if abs(current_progress - self._last_debug_progress) > 0.1:
                    print(f"DEBUG: Progress update: {current_progress:.2f}")
                    self._last_debug_progress = current_progress
            else:
                print(f"DEBUG: Initial progress: {current_progress:.2f}")
                self._last_debug_progress = current_progress

        return {"PASS_THROUGH"}

    # --- Generation Logic ---
    def generate_g4f_code(self, prompt, chat_history, model, system_prompt):
        """Generate AI response in a separate thread.

        Args:
            prompt (str): User input text.
            chat_history: Collection of previous chat messages.
            model (str): AI model name.
            system_prompt (str): System prompt for the AI.
        """
        print("DEBUG: ===== THREAD STARTED - generate_g4f_code method called =====")

        self.logger.info("Starting generation")
        self.console.print("[blue]Generating response...[/blue]")
        print(f"DEBUG: Starting generation with model: {model}")
        print(f"DEBUG: Prompt length: {len(prompt)}")

        # Format chat messages
        self.console.print("[cyan]Formatting chat messages...[/cyan]")
        print("DEBUG: Formatting chat messages")
        formatted_messages = [{"role": "system", "content": system_prompt}]
        for message in chat_history[-10:]:
            role = "assistant" if message.type == "assistant" else message.type.lower()
            content = (
                f"```\n{message.content}\n```"
                if message.type == "assistant"
                else message.content
            )
            formatted_messages.append({"role": role, "content": content})
        if self.is_image_model:
            formatted_messages.append({"role": "user", "content": prompt})
        else:
            formatted_messages.append({"role": "user", "content": wrap_prompt(prompt)})

        print(f"DEBUG: Formatted {len(formatted_messages)} messages")

        # Check if model is supported and get stream capability safely
        self.console.print("[cyan]Checking model support...[/cyan]")
        print(f"DEBUG: Checking if model {model} supports streaming")
        stream = False
        try:
            if model in g4f.models.ModelUtils.convert:
                stream = g4f.models.ModelUtils.convert[
                    model
                ].best_provider.supports_stream
                print(f"DEBUG: Model {model} streaming support: {stream}")
            else:
                print(f"DEBUG: Model {model} not found in g4f converter")
                self.logger.warning(
                    f"Model {model} not found in g4f.models.ModelUtils.convert, using non-streaming"
                )
        except Exception as e:
            print(f"DEBUG: Error checking stream support: {e}")
            self.logger.warning(
                f"Error checking stream support for {model}: {e}, using non-streaming"
            )

        try:
            print("DEBUG: Creating g4f client")
            self.console.print("[cyan]Creating AI client...[/cyan]")
            client = g4f.client.Client()
            with self._progress_lock:
                self._progress = 0.1  # Initializing

            if stream:
                completion_text = ""
                self.logger.debug("Using streaming response")
                self.console.print("[magenta]Streaming response...[/magenta]")
                print("DEBUG: Starting streaming response")

                with Live(
                    console=self.console, refresh_per_second=30, transient=False
                ) as live:
                    chunk_count = 0
                    print("DEBUG: Starting to receive chunks")
                    for chunk in stream_response(formatted_messages, model):
                        if self.is_cancelled:
                            self.logger.warning("Stream cancelled by user")
                            self.console.print(
                                "[yellow]Generation cancelled by user[/yellow]"
                            )
                            self.cancel_done = True
                            return

                        print(
                            f"DEBUG: Received chunk {chunk_count}: {repr(chunk)[:100]}..."
                        )

                        # Parse chunk if it's in SSE format (data: {"content": "..."})
                        if isinstance(chunk, str):
                            if "data: " in chunk:
                                cleaned_chunk = chunk.replace("data: ", "").strip()
                                self.logger.debug(
                                    f"Raw chunk: {repr(chunk)} -> Cleaned: {repr(cleaned_chunk)}"
                                )
                                try:
                                    chunk_data = json.loads(cleaned_chunk)
                                    content = chunk_data.get("content", "")
                                    if (
                                        content is None
                                    ):  # Handle cases where content might be null
                                        content = ""
                                    self.logger.debug(
                                        f"Parsed chunk content: {repr(content)}"
                                    )
                                except json.JSONDecodeError as e:
                                    print(f"DEBUG: JSON decode error: {e}")
                                    self.logger.warning(
                                        f"Invalid chunk format: {repr(chunk)} - Error: {str(e)}"
                                    )
                                    content = chunk  # Fallback to raw chunk
                            else:
                                content = chunk  # Plain text chunk

                        completion_text += content or ""
                        chunk_count += 1
                        with self._progress_lock:
                            # Dynamic progress: assume up to 0.7 during streaming
                            self._progress = min(
                                0.7, 0.1 + (0.6 * (chunk_count / 100.0))
                            )
                        markdown_output = Markdown(completion_text.strip())
                        live.update(markdown_output, refresh=True)
                    with self._progress_lock:
                        self._progress = 0.8  # Stream complete
                # print(completion_text)
            else:
                self.logger.debug("Using non-streaming response")
                self.console.print(
                    "[magenta]Generating non-streaming response...[/magenta]"
                )
                print("DEBUG: Using non-streaming response")
                with self._progress_lock:
                    self._progress = 0.3  # Sending request
                print("DEBUG: Sending request to AI")
                response = client.chat.completions.create(
                    model=model, messages=formatted_messages
                )
                print("DEBUG: Received response from AI")
                with self._progress_lock:
                    self._progress = 0.7  # Response received
                completion_text = str(response.choices[0].message.content)
                print(f"DEBUG: Response text length: {len(completion_text)}")
                with self._progress_lock:
                    self._progress = 0.8  # Processing response
                self.console.print(Markdown(completion_text.strip()))
                if self.is_cancelled:
                    self.logger.warning("Non-streaming operation cancelled")
                    self.console.print("[yellow]Generation cancelled by user[/yellow]")
                    self.cancel_done = True
                    return

            print("DEBUG: Starting response processing")
            self.console.print("[cyan]Processing AI response...[/cyan]")

            # Process response into code buffers
            if self.is_image_model:
                print("DEBUG: Processing as image model")
                self.code_buffers = [
                    f"# Image Description:\n# {completion_text.strip()}"
                ]
            else:
                print("DEBUG: Processing as code model")
                # Clean the response to remove echoed prompts
                print(f"DEBUG: Original response preview: {completion_text[:200]}...")
                cleaned_response = self.clean_response(completion_text, prompt)
                print(f"DEBUG: Cleaned response preview: {cleaned_response[:200]}...")

                code_blocks = re.findall(
                    r"```(?:python)?\s*\n(.*?)\n```", cleaned_response, re.DOTALL
                )
                if not code_blocks:
                    code_blocks = re.findall(
                        r"```(.*?)```", cleaned_response, re.DOTALL
                    )
                print(f"DEBUG: Found {len(code_blocks)} code blocks")
                self.code_buffers = (
                    [
                        re.sub(r"^python", "", code.strip(), flags=re.MULTILINE)
                        for code in code_blocks
                    ]
                    if code_blocks
                    else [cleaned_response]
                )

            with self._progress_lock:
                self._progress = 0.9  # Finalizing
            print("DEBUG: Generation process completed successfully")
            self.logger.debug("Generation complete")
            self.console.print("[magenta]Generation completed[/magenta]")
            self.is_done = True

        except Exception as e:
            print(f"DEBUG: Exception in generation: {str(e)}")
            print(f"DEBUG: Full traceback: {traceback.format_exc()}")
            self.logger.error(
                f"Error in generation: {str(e)}\n{traceback.format_exc()}"
            )
            self.console.print(f"[red]Error during generation:[/red] {str(e)}")
            self.error = e
            self.is_cancelled = True
            self.cancel_done = True

    # --- Helper Methods ---
    def get_system_prompt(self, model_name):
        """Determine the appropriate system prompt based on the model type.

        Args:
            model_name (str): Name of the AI model.

        Returns:
            str: System prompt (image or code-specific).
        """
        try:
            if os.path.exists(JSON_PATH):
                with open(JSON_PATH, "r") as f:
                    config = json.load(f)
                    image_models = config.get("image_models", [])
                    if model_name in image_models:
                        self.is_image_model = True
                        self.logger.info(f"Detected image model: {model_name}")
                        self.console.print(
                            f"[purple]Image model detected: {model_name}[/purple]"
                        )
                        return IMAGE_SYSTEM_PROMPT
            else:
                self.logger.warning("Model config file not found")
                self.console.print("[yellow]Model config file not found[/yellow]")
        except Exception as e:
            self.logger.error(f"Error reading JSON config: {str(e)}")
            self.console.print(f"[red]Error reading model config: {str(e)}[/red]")
        return code_system_prompt

    def clean_response(self, response, original_prompt):
        """Clean the AI response to remove echoed prompts and unnecessary content.

        Args:
            response (str): The full AI response
            original_prompt (str): The original user prompt that might be echoed

        Returns:
            str: Cleaned response without echoed prompts
        """
        print(f"DEBUG: Cleaning response. Original prompt: '{original_prompt}'")

        # Remove the original prompt if it appears at the beginning of the response
        lines = response.split("\n")
        cleaned_lines = []

        # Skip lines that match or closely match the original prompt
        prompt_words = set(original_prompt.lower().split())
        prompt_lower = original_prompt.lower()

        for i, line in enumerate(lines):
            line_stripped = line.strip()
            line_lower = line_stripped.lower()
            line_words = set(line_lower.split())

            # Skip empty lines at the beginning
            if not line_stripped and not cleaned_lines:
                continue

            # If this line contains the exact prompt or most of the prompt words, skip it
            if (
                prompt_lower in line_lower
                or line_lower in prompt_lower
                or (
                    len(prompt_words) > 2
                    and len(prompt_words.intersection(line_words))
                    > len(prompt_words) * 0.6
                )
            ):
                print(f"DEBUG: Skipping line that matches prompt: '{line_stripped}'")
                continue

            # Skip common AI response patterns that echo the prompt
            skip_patterns = [
                "you asked",
                "here's",
                "i'll help",
                "to create",
                "for your request",
                "you want",
                "you're asking",
                "you need",
                "let me help",
                "i understand",
                "based on your",
                "according to",
                "as requested",
                "you mentioned",
                "here is",
                "i'll create",
                "i'll make",
                "let's create",
                "let's make",
            ]

            if any(line_lower.startswith(pattern) for pattern in skip_patterns):
                print(f"DEBUG: Skipping AI pattern line: '{line_stripped}'")
                continue

            # Keep the line
            cleaned_lines.append(line)

        result = "\n".join(cleaned_lines).strip()
        print(f"DEBUG: Cleaned response preview: '{result[:150]}...'")
        return result

    def callback(self, context, code_buffers, is_image_model):
        """Process the generated response and update Blender state.

        Args:
            context: Blender context.
            code_buffers (list): List of generated code or text blocks.
            is_image_model (bool): Whether the model is an image model.
        """
        if self.is_cancelled:
            self.logger.warning("Callback skipped due to cancellation")
            self.console.print("[yellow]Execution skipped due to cancellation[/yellow]")
            self.cancel_done = True
            return

        # Update chat history with user input
        self.logger.debug("Adding user message to chat history")
        self.console.print("[blue]Updating chat history...[/blue]")
        message = context.scene.g4f_chat_history.add()
        message.type = "user"
        message.content = context.scene.g4f_chat_input
        context.scene.g4f_chat_input = ""

        if not code_buffers:
            self.logger.warning("No code buffers to process")
            self.console.print("[yellow]No code generated to execute[/yellow]")
            return

        if is_image_model:
            response_content = code_buffers[0]
            self.logger.info("Image description stored")
            self.console.print("[purple]Image description stored[/purple]")
        else:
            safe_builtins = globals().copy()
            local_namespace = {}

            executed_codes = []
            for i, blender_code in enumerate(code_buffers):
                if not blender_code.strip():
                    self.logger.debug(f"Skipping empty code block {i + 1}")
                    continue

                self.logger.info(f"Processing code block {i + 1}/{len(code_buffers)}")
                self.console.print(
                    f"[green]Processing code block {i + 1}/{len(code_buffers)}...[/green]"
                )

                # Optionally preview code before execution (configurable via scene property)
                if (
                    hasattr(context.scene, "g4f_preview_code")
                    and context.scene.g4f_preview_code
                ):
                    self.console.print(
                        f"[cyan]Preview:[/cyan]\n```python\n{blender_code}\n```"
                    )
                    self.report(
                        {"INFO"}, f"Previewing code block {i + 1} - check console"
                    )
                    continue  # Skip execution in preview mode

                try:
                    # Compile first to catch syntax errors early
                    compiled_code = compile(
                        blender_code, f"<AI_code_block_{i + 1}>", "exec"
                    )

                    # Set up context override
                    override = bpy.context.copy()
                    override["selected_objects"] = list(bpy.context.scene.objects)
                    with context.temp_override(**override):
                        exec(compiled_code, safe_builtins, local_namespace)

                    self.logger.info(f"Code block {i + 1} executed successfully")
                    self.console.print(
                        f"[bold green]Code block {i + 1} executed successfully[/bold green]"
                    )
                    executed_codes.append(blender_code)

                except SyntaxError as se:
                    error_msg = f"Syntax error in block {i + 1}: {str(se)}\nLine {se.lineno}: {se.text}"
                    self.logger.error(error_msg + f"\n{traceback.format_exc()}")
                    self.console.print(f"[red]{error_msg}[/red]")
                    failed_code = append_error_as_comment(blender_code, error_msg)
                    executed_codes.append(failed_code)
                    self.report({"ERROR"}, f"Syntax error in block {i + 1}: {se}")

                except Exception as e:
                    error_msg = f"Error executing block {i + 1}: {str(e)}"
                    self.logger.error(error_msg + f"\n{traceback.format_exc()}")
                    self.console.print(f"[red]{error_msg}[/red]")
                    full_traceback = traceback.format_exc()
                    failed_code = append_error_as_comment(blender_code, full_traceback)
                    executed_codes.append(failed_code)
                    self.report({"ERROR"}, error_msg)

            response_content = (
                "\n\n".join(executed_codes) if executed_codes else code_buffers[0]
            )

        # Add response to chat history
        self.logger.debug("Adding assistant response to chat history")
        self.console.print("[blue]Adding response to chat history[/blue]")
        message = context.scene.g4f_chat_history.add()
        message.type = "assistant"
        message.content = response_content

        # Create new text document with the AI response
        if not is_image_model and code_buffers:
            self.logger.debug("Creating new text document with AI response")
            self.console.print("[blue]Creating new text document...[/blue]")
            try:
                # Create a new text datablock
                text_name = "AI_Response"

                # Ensure unique name if text already exists
                counter = 1
                while text_name in bpy.data.texts:
                    text_name = f"AI_Response_{counter:03d}"
                    counter += 1

                # Create the text datablock
                text_datablock = bpy.data.texts.new(name=text_name)

                # Add the full response content including the formatted code
                full_response = "\n".join(code_buffers)
                text_datablock.write(full_response)

                # Try to open it in a text editor if possible
                try:
                    # Look for an existing text editor area or create one
                    text_editor_found = False
                    for area in context.screen.areas:
                        if area.type == "TEXT_EDITOR":
                            # Set the text in the existing text editor
                            area.spaces.active.text = text_datablock
                            text_editor_found = True
                            break

                    # If no text editor found, try to open the text in a new area
                    if not text_editor_found:
                        # Find the largest area that we can split
                        largest_area = max(
                            context.screen.areas, key=lambda a: a.width * a.height
                        )
                        if largest_area and largest_area.type not in ["TEXT_EDITOR"]:
                            # Override context to split the area
                            with context.temp_override(area=largest_area):
                                bpy.ops.screen.area_split(
                                    direction="VERTICAL", factor=0.5
                                )

                            # Set the new area to text editor
                            new_area = context.screen.areas[-1]
                            new_area.type = "TEXT_EDITOR"
                            new_area.spaces.active.text = text_datablock

                except Exception as e:
                    self.logger.warning(f"Could not open text editor: {str(e)}")
                    # Text is still created, just not opened

                self.logger.info(f"Created text document: {text_name}")
                self.console.print(f"[green]Created text document: {text_name}[/green]")
                self.report(
                    {"INFO"}, f"AI response saved to text document: {text_name}"
                )

            except Exception as e:
                self.logger.error(f"Error creating text document: {str(e)}")
                self.console.print(f"[red]Error creating text document: {str(e)}[/red]")
                self.report({"WARNING"}, f"Could not create text document: {str(e)}")

        context.scene.g4f_button_pressed = False
        context.scene.g4f_progress = 1.0  # Mark completion
        self.is_done = True
        self.logger.info("Callback operation completed")
        self.console.print("[bold cyan]Operation completed[/bold cyan]")

    def cleanup(self, context):
        """Clean up resources after generation completes or is cancelled.

        Args:
            context: Blender context.
        """
        print("DEBUG: Cleanup method called")

        # Clear the current instance if it's this one
        if self.__class__._current_instance == self:
            self.__class__._current_instance = None
            print("DEBUG: Cleared current instance")

        try:
            if self._timer is not None:
                print("DEBUG: Removing timer")
                context.window_manager.event_timer_remove(self._timer)
                self._timer = None
            if self._thread is not None and self._thread.is_alive():
                print("DEBUG: Joining thread")
                self._thread.join(timeout=1.0)
            print("DEBUG: Resetting UI state")
            context.scene.g4f_button_pressed = False
            context.scene.g4f_progress = 0.0
            with self._progress_lock:
                self._progress = 0.0
            self.code_buffers = []
            self.is_done = False
            self.is_cancelled = False
            self.cancel_done = False
            self.error = None
            self.is_image_model = False
            self.logger.info("Cleanup completed successfully")
            self.console.print("[yellow]Cleanup completed[/yellow]")
        except Exception as e:
            self.logger.error(f"Error during cleanup: {str(e)}")


class G4F_OT_Cancel(bpy.types.Operator):
    """Cancel the current AI generation operation."""

    bl_idname = "g4f.cancel"
    bl_label = "Cancel Generation"
    bl_description = "Cancel the current AI generation process"

    @classmethod
    def poll(cls, context):
        """Check if there's an operation to cancel."""
        return context.scene.g4f_button_pressed

    def execute(self, context):
        """Cancel the current operation."""
        print("DEBUG: Manual cancel requested")
        if G4F_OT_Callback.cancel_current_operation():
            self.report({"INFO"}, "Generation cancelled")
            print("DEBUG: Successfully cancelled operation")
        else:
            self.report({"WARNING"}, "No operation to cancel")
            print("DEBUG: No operation found to cancel")
        return {"FINISHED"}


class G4F_TEST_OT_TestModels(bpy.types.Operator):
    """Checks for working models and updates the list of active models.
    This operator is used to test all available models and update the list of active models.
    """

    bl_idname = "g4f.update_model_list"
    bl_label = "Test g4f Models"
    bl_options = {"REGISTER"}
    bl_description = "Test all available models and update the list of active models.\n This may take a while."

    _timer = None
    _loop = None
    _task = None
    working = []
    is_working = False

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return not (
            Module_Updater.is_working
            or G4F_TEST_OT_TestModels.is_working
            or context.scene.g4f_button_pressed
        )

    def modal(self, context: bpy.types.Context, event: bpy.types.Event) -> set:
        """Handle timer events for asynchronous task completion."""

        if event.type == "TIMER":
            self._loop.run_until_complete(asyncio.sleep(0))  # Process pending tasks

            if self._task.done():
                self.logger.debug("Task is done, cleaning up")
                context.window_manager.event_timer_remove(self._timer)
                self._loop.stop()
                self._loop.close()

                non_working_models = set(g4f.models._all_models) - set(self.working)
                non_working_models = list(non_working_models)
                self.logger.info(f"Non-working models: {non_working_models}")

                path = JSON_PATH

                if not os.path.exists(path):
                    self.logger.debug(f"Creating new JSON file at {path}")
                    with open(path, "w") as f:
                        json.dump({"active": [], "deprecated": []}, f)

                with open(path) as f:
                    data = json.load(f)
                data["active"] = self.working
                data["deprecated"] = non_working_models
                with open(path, "w") as f:
                    json.dump(data, f)
                    self.logger.info("Updated model information saved to JSON")

                create_models()
                context.area.tag_redraw()
                self.logger.debug("Redrawing context area")
                G4F_TEST_OT_TestModels.is_working = False
                self.logger.info("Model testing completed")

                return {"FINISHED"}
        return {"PASS_THROUGH"}

    async def run_provider(self, model):
        self.logger.debug(f"Testing model: {model}")
        try:
            client = AsyncClient()
            response = await client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": "Hello"}],
            )
            self.logger.debug(f"{model}: {response.choices[0].message.content}")
            self.working.append(model)
        except Exception as e:
            self.logger.debug(f"{model} failed: {e}")

    async def run_all(self):
        print("Starting async model tests")
        calls = [self.run_provider(provider) for provider in g4f.models._all_models]
        await asyncio.gather(*calls)

    def execute(self, context):
        self.logger = setup_logger()
        self.logger.info("Starting model tests")

        # Reset lists
        self.working = []
        G4F_TEST_OT_TestModels.is_working = True

        # Create and set up a new event loop
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self.logger.info("Created new event loop")
        self._task = self._loop.create_task(self.run_all())
        self.logger.info("Created task to run all models")

        # Start the modal timer
        self._timer = context.window_manager.event_timer_add(0.1, window=context.window)
        context.window_manager.modal_handler_add(self)

        return {"RUNNING_MODAL"}

    def cancel(self, context):
        if self._timer:
            context.window_manager.event_timer_remove(self._timer)
        if self._loop and self._loop.is_running():
            self._loop.stop()
            self._loop.close()
