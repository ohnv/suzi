from dataclasses import dataclass
from typing import Any, cast, override
from textual import on, work
from textual.events import Mount
from textual.reactive import Reactive, reactive
from textual.app import ComposeResult
from textual.containers import Container, Horizontal, Vertical

from ailine.common.services import Services
from ailine.common.utils import select_to_str
from ailine.core.plugin_manager import PluginManager
from ailine.core.action.models import SourceConfig, TransformAction, ProcessMode
from textual.widgets import Label, Select, Button, TextArea, Input

from ailine.core.plugin_interface.datasource_provider_plugin import DatasourceProviderPlugin
from ailine.ui.generic.inputs import NvInput, NvTextArea
from ailine.ui.generic.route import DataChanged
from ailine.ui.generic.modals import SelectItemModal

class TransformProviderSettings(Container):
    """
    Renders input controls for:
        - Provider
        - Provider Model
    """

    action: Reactive[TransformAction | None] = reactive(None)
    _plugin_manager: PluginManager

    def __init__(self, action: TransformAction | None, disabled: bool = False):
        super().__init__()
        self.action = action
        self.disabled = disabled
        self._plugin_manager = Services.get(PluginManager)

    @override
    def compose(self) -> ComposeResult:

        providerErrorLabel = Label(
            "Provider unavailable.", 
            id="action-provider-error-label",
            classes="error-label",
            )
        providerErrorLabel.display = False

        with Vertical(classes="h-auto v-gap-1"):
            with Vertical():
                yield Label("Transform Provider", classes="input-label")
                yield Select([],
                            value=Select.BLANK,
                            id="transform-provider",
                            allow_blank=True,
                            compact=True,
                            disabled=self.disabled)
                yield providerErrorLabel
            with Vertical():
                yield Label("Model", classes="input-label")
                yield Select[str]([],
                            value=Select.BLANK,
                            id="transform-model",
                            allow_blank=True,
                            compact=True,
                            disabled=self.disabled)
                
    async def on_mount(self) -> None:
        _ = self.call_after_refresh(self.populate_controls)
        
    async def watch_action(self) -> None:
        if not self.is_mounted:
            return
        
        _ = self.populate_controls()

    @work(exclusive=True)
    async def populate_controls(self):

        if self.action is None:
            return

        action = self.action
        
        # 1. Gather ALL async data first, before touching any UI
        providerErrorLabel = Label(
            "Provider unavailable.", 
            id="provider-error-label",
            classes="error-label",
        )

        providerErrorLabel.display = False

        # Determine list of available providers. Mark any which did not initialize properly.
        provider_options: list[tuple[str, str]] = []
        for k, v in self._plugin_manager.transform_providers.items():
            label = k
            if v.state == "error":
                label += " (Error)"
            if v.state == "uninitialized":
                label += " (Not Initialized)"

            provider_options.append((label, k))

        # If the action has specified a provider which does not exist (e.g. maybe the
        # action config was copied from the internet, and the user does not have this
        # plugin installed) then add it to the list but display it as unknown.
        exists = self._plugin_manager.transform_providers.get(self.action.transform_provider_id)
        if exists is None:
            provider_options.append((
                f"{self.action.transform_provider_id} (Unknown Provider)", 
                self.action.transform_provider_id))

        model_options: list[tuple[str, str]] = []
        if action.transform_provider_id != "":
            provider = self._plugin_manager.transform_providers.get(action.transform_provider_id)
            if provider:
                model_options = [(id, id) for id in await provider.get_model_list()]
        
        # 2. Check if we're still current AFTER all async work
        if action is not self.action:
            print("Action changed during populate_controls, bailing out")
            return
        
        # 3. Apply all UI changes in one synchronous block
        self._apply_ui_state(action, provider_options, model_options)

    def _apply_ui_state(
        self, 
        action: TransformAction, 
        provider_options: list[tuple[str, str]], 
        model_options: list[tuple[str, str]]
    ) -> None:
        """Synchronously applies all UI state - no awaits here!"""
        ui_provider = cast(Select[str], self.query_exactly_one("#transform-provider", Select))
        ui_model = cast(Select[str], self.query_exactly_one("#transform-model", Select))
        
        # Set options and values together
        ui_provider.set_options(provider_options)
        ui_model.set_options(model_options)
        
        with self.prevent(Select.Changed):
            ui_provider.value = action.transform_provider_id if action.transform_provider_id else Select.BLANK
            
            # Validate model exists in options before setting
            valid_models = {opt[1] for opt in model_options}
            if action.transform_model_id and action.transform_model_id in valid_models:
                ui_model.value = action.transform_model_id
            else:
                ui_model.value = Select.BLANK
                
        _ = self.populate_selection_errors()

    def _populate_transform_provider(self):
        """Populates the Select element with available transform providers"""
        ui_provider = cast(Select[str], self.query_exactly_one("#transform-provider", Select))
        options = [(key, key) for key, _ in self._plugin_manager.transform_providers.items()]
        ui_provider.set_options(options)

    def _set_transform_provider(self, action: TransformAction):
        """Sets the UI to reflect the underlying transform provider model"""
        try:
            ui_provider = cast(Select[str],self.query_exactly_one("#transform-provider", Select))
            with self.prevent(Select.Changed):
                if action.transform_provider_id == "":
                    ui_provider.value = Select.BLANK
                else:
                    ui_provider.value = action.transform_provider_id
        except Exception as e:
            print("Error in _set_transform_provider")
            print(e)
            self.notify("Error setting Transform Provider. Possible data corruption. Edit transform file manually.",
                        severity="error")

    async def _populate_transform_models(self, action: TransformAction) -> None:
        """Populates the Select element with available transform models"""
        ui_model = cast(Select[str], self.query_exactly_one("#transform-model", Select))

        if action.transform_provider_id == "":
            ui_model.set_options([])
        else:
            provider = self._plugin_manager.transform_providers.get(action.transform_provider_id)
            if(provider is None):
                self.notify("Invalid provider selected or plugin not available.")
                ui_model.set_options([])
                return

            model_options = [(id, id) for id in await provider.get_model_list()]
            print("Setting model options to: ", model_options)
            ui_model.set_options(model_options)

    async def _set_transform_model(self, action: TransformAction) -> None:
        """Sets the UI to reflect the underlying transform provider model"""
        try:
            ui_model = cast(Select[str], self.query_exactly_one("#transform-model", Select))
            with self.prevent(Select.Changed):
                if action.transform_model_id == "":
                    ui_model.value = Select.BLANK
                else:
                    ui_model.value = action.transform_model_id

            _ = self.populate_selection_errors()

        except Exception as e:
            print("Error in _set_transform_model")
            print(e)
            self.notify("Error setting Transform Model. Possible data corruption. Edit transform file manually.",
                        severity="error")
            
    @work(exclusive=True)
    async def populate_selection_errors(self):
        if self.action is None:
                available = True
        else:
            available = await self._plugin_manager.check_action_provider_available(self.action.transform_provider_id)
        
        provider_label = self.query_exactly_one("#action-provider-error-label", Label)
        model_select = self.query_exactly_one("#transform-model", Select)

        if not available:
            provider_label.display = True
            model_select.disabled = True
        else:
            provider_label.display = False
            model_select.disabled = False
     
    @on(Select.Changed, "#transform-provider")
    async def on_transform_provider_changed(self, event: Select.Changed) -> None:
        """
        Updates the underlying model and, depending on change state, updates
        available model selection list and so on.
        """
        if self.action is None:
            return

        new_provider = select_to_str(event.select.value)
        if self.action.change_transform_provider(new_provider):
            await self._populate_transform_models(self.action)
            await self._set_transform_model(self.action)
            _ = self.post_message(DataChanged())
        _ = event.stop()        

    @on(Select.Changed, "#transform-model")
    def on_transform_model_changed(self, event: Select.Changed) -> None:
        if self.action is None:
            return

        new_model = select_to_str(event.select.value)
        if self.action.change_model(new_model):
            _ = self.post_message(DataChanged())
        
        _ = event.stop()        


class TransformInstructionSettings(Container):
    """
    Renders input controls allowing the user to modify the core instructions of
    a Transform, including what instructions are to be supplied to the called 
    AI/tool.
    """

    action = reactive[TransformAction | None](None)

    def __init__(self, action: TransformAction | None, disabled: bool = False):
        super().__init__();
        self.action = action
        self.disabled = disabled
    
    @override
    def compose(self) -> ComposeResult:
        with Vertical(classes="v-gap-1"):
            with Vertical():
                yield Label("Field to modify", classes="input-label")
                yield NvInput(self.action.field_to_modify if self.action else "", 
                            id="field-to-modify",
                            placeholder="Enter a valid field...", 
                            compact=True,
                            disabled=self.disabled)
            with Vertical():
                yield Label("Process mode", classes="input-label")
                yield Select[ProcessMode](
                            [
                                ("Insert", "insert"),
                                ("Append (Start)", "append-start"),
                                ("Append (End)", "append-end"),
                                ("Overwrite", "overwrite")
                             ],
                            value=(self.action.process_mode if self.action else Select.BLANK),
                            id="process-mode",
                            allow_blank=False,
                            compact=True,
                            disabled=self.disabled)
                
    def watch_action(self):
        if not self.is_mounted:
            return
        
        self.set_ui_fields()

    def set_ui_fields(self):

        if self.action is None:
            return

        field_to_modify = self.query_exactly_one("#field-to-modify", NvInput)
        field_to_modify.value = self.action.field_to_modify

        sl = cast(Select[ProcessMode], self.query_exactly_one(Select))
        sl.value = self.action.process_mode
                
    @on(Input.Changed, "#field-to-modify")
    def on_field_to_modify_changed(self, event: Input.Changed):
        if self.action is None:
            return

        value = event.input.value
        changed = value != self.action.field_to_modify

        if(changed):
            self.action.field_to_modify = event.input.value
            self.post_message(DataChanged())

    @on(Select.Changed, "#process-mode")
    def on_process_mode_changed(self, event: Select.Changed):
        if self.action is None:
            return
        
        value = cast(ProcessMode, event.select.value)
        changed = value != self.action.process_mode

        if(changed):
            self.action.process_mode = value
            self.post_message(DataChanged())


class SourceConfigSettings(Container):

    @dataclass
    class SourceChanged(DataChanged):
        source_id: str

    @dataclass
    class SourceProviderChanged(DataChanged):
        source_provider_id: str

    _plugin_manager: PluginManager
    data_source_providers: dict[str, DatasourceProviderPlugin[Any]]

    source_config: reactive[SourceConfig] = reactive[SourceConfig](SourceConfig())

    def __init__(self, source: SourceConfig, disabled: bool = False):
        super().__init__();
        self.source_config = source
        self.can_focus = True
        self._plugin_manager = Services.get(PluginManager)
        self.data_source_providers = self._plugin_manager.datasource_providers
        self.disabled = disabled

    def compose(self) -> ComposeResult:

        providerErrorLabel = Label(
            "Provider unavailable.", 
            id="provider-error-label",
            classes="error-label",
            )

        providerErrorLabel.display = False

        # Determine list of available providers. Mark any which did not initialize properly.
        transformed: list[tuple[str, str]] = []
        for k, v in self.data_source_providers.items():
            label = k
            if v.state == "error":
                label += " (Error)"
            if v.state == "uninitialized":
                label += " (Not Initialized)"

            transformed.append((label, k))

        # If the action has specified a provider which does not exist (e.g. maybe the
        # action config was copied from the internet, and the user does not have this
        # plugin installed) then add it to the list but display it as unknown.
        exists = self.data_source_providers.get(self.source_config.source_provider_id)
        if exists is None:
            transformed.append((
                f"{self.source_config.source_provider_id} (Unknown Provider)", 
                self.source_config.source_provider_id))


        with Vertical(classes="v-gap-1"):
            with Vertical():
                yield Label("Source Provider", classes="input-label")
                yield Select([("No selection", "")] + transformed,
                            value=self.source_config.source_provider_id,
                            id="data-source-provider",
                            allow_blank=False,
                            compact=True,
                            disabled=self.disabled)
                yield providerErrorLabel
            with Vertical():
                with Horizontal():
                    yield Label("Source: ", classes="input-label")
                    yield Label(self.source_config.source_id or "None selected", id="data-source-id")
                yield Button("Select", 
                            id="select-modal-btn", 
                            compact=True,
                            classes="w-100",
                            disabled=self.disabled)
                
    def on_mount(self, event: Mount) -> None:
        _ = self.call_after_refresh(self.update_ui)

    def watch_source_config(self):
        if not self._is_mounted:
            return
        
        _ = self.update_ui()

    @on(Select.Changed, "#data-source-provider")
    def _provider_changed(self, event: Select.Changed) -> None:
        new_provider = select_to_str(event.select.value)

        changed = self.source_config.change_source_provider(new_provider)
        if(changed):
            self.update_model_label()
            _ = self.post_message(SourceConfigSettings.SourceChanged(""))
            _ = self.post_message(SourceConfigSettings.SourceProviderChanged(
                self.source_config.source_provider_id))
            _ = self.update_ui()

    @work(exclusive=True)
    @on(Button.Pressed, "#select-modal-btn")
    async def _open_data_source_modal(self):

        if self.source_config.source_provider_id != "":
            provider = self._plugin_manager.datasource_providers.get(self.source_config.source_provider_id)
            
            if(provider is None):
                print("Error: Provider was none!")
                self.notify("Error obtaining data source provider. Is the provider running?")
                return
            
            source_options = await provider.get_all_data_sources()

            res = await self.app.push_screen_wait( # type: ignore
                SelectItemModal("Select data source", source_options, None)) 

            if(res is None):
                return

            self.source_config.source_id = res
            self.update_model_label();

            _ = self.post_message(SourceConfigSettings.SourceChanged(res))
            _ = self.post_message(DataChanged())
        
        else:
            self.notify("Select a provider first.")

    @work(exclusive=True)
    async def update_ui(self):
        self.update_model_label()
        s = cast(Select[str], self.query_exactly_one("#data-source-provider", Select))
        s.value = self.source_config.source_provider_id

        provider_label = self.query_exactly_one("#provider-error-label", Label)
        modal_button = self.query_exactly_one("#select-modal-btn", Button)

        # Show an error label + disable the select button if provider is unavailable.
        available = await self._plugin_manager.check_provider_available(self.source_config)
        if not available:
            provider_label.display = True
            modal_button.disabled = True
        else:
            provider_label.display = False
            modal_button.disabled = False

    def update_model_label(self):
        label = self.query_exactly_one("#data-source-id", Label)
        label.update(self.source_config.source_id)
            

class TransformInstructionTextArea(Vertical):

    action: reactive[TransformAction | None] = reactive(None)

    def __init__(self, 
                 action: TransformAction | None, 
                 disabled: bool = False):
        super().__init__()
        self.action = action
        self.disabled = disabled
      
    @override
    def compose(self) -> ComposeResult:
        yield Label("Instructions", classes="input-label")
        yield NvTextArea(self.action.instruction_template if self.action else "",
                        id="instruction-template",
                        tab_behavior="indent",
                        disabled=self.disabled)
                
    @on(TextArea.Changed, "#instruction-template")
    def on_instruction_template_changed(self, event: TextArea.Changed):

        if self.action is None:
            return

        value = event.text_area.text
        changed = value != self.action.instruction_template

        if(changed):
            self.action.instruction_template = value
            _ = self.post_message(DataChanged())

    def watch_action(self):
        if not self._is_mounted:
            return
        
        if self.action is None:
            return
        
        text_area = self.query_exactly_one(NvTextArea)
        text_area.text = self.action.instruction_template
