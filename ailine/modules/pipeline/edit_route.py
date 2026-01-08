from typing import override

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Grid
from textual.widget import Widget
from textual.widgets import Button

from ailine.common.channel import BroadcastMessage
from ailine.common.echo import Echo
from ailine.common.services import Services
from ailine.common.utils import debounce
from ailine.core.pipeline.models import ActionStep, Pipeline
from ailine.core.pipeline.store import PipelineStore
from ailine.core.plugin_manager import PluginManager
from ailine.modules.pipeline.edit_pipeline_step import (
    ActionSelection,
    ActionStepBasicConfig,
    ActionStepConfigView,
)
from ailine.modules.pipeline.pipeline_step_list import (
    PipelineStepList,
    PipelineStepListItem,
)
from ailine.ui.generic.containers import BorderedContainer
from ailine.ui.generic.distinct_mode import DistinctMode
from ailine.ui.generic.route import DataChanged, Route
from ailine.ui.generic.save_file import FileSavedAs
from ailine.ui.widgets.mode_router import ModeRouter


class EditPipelineMode(DistinctMode):
    CSS_PATH = "pipeline.tcss"
    AUTO_FOCUS = "#pipeline-step-list"

    def __init__(self, contents: Widget):
        super().__init__("tab-pipelines", contents)

        self.channel.listen(self.handle_channel_update)

    def handle_channel_update(self, msg: BroadcastMessage[str], *args: object, **kwargs: object):
        if msg.type == "switch-mode" and msg.data == "tab-pipelines":    
            try:
                edit_route = self.query_exactly_one(EditPipelineRoute)
                edit_route.reload_pipeline()
            except Exception:
                # Not guaranteed to be open, so this is no issue. Just continue.
                ...


class EditPipelineRoute(Route):
    """
    Screen showing edit controls for a single Pipeline. Currently renders a 4-pane view,
    - Steps (ordered by dependencies)
    - Basic step config (once a step is selected)
    - Action datasource / batch config (once selected)
    - Action configurations (once selected)

    This widget orchestrates some data passing between the different panes, as there are 
    instances where e.g. updating data in 1 pane needs to be reflected in the other
    """

    BINDINGS = [
        Binding("`", "go_back", "Go back", priority=True),
        Binding("ctrl+a", "new_step", "New step"),
    ]

    pipeline_store: PipelineStore

    filename: str
    pipeline: Pipeline
    selected_step: ActionStep | None
    echo: Echo

    def __init__(self, filename: str):
        super().__init__()
        self.pipeline_store = Services.get(PipelineStore)
        self.filename = filename
        self.transform_providers = Services.get(PluginManager).transform_providers
        self.echo = Services.get(Echo)
        self._load_pipeline()
        if len(self.pipeline.steps) == 0:
            self.pipeline.steps.append(ActionStep())
        self.selected_step = None
        
    @property
    @override
    def title(self) -> str:
        return "edit-pipeline"

    @override
    def compose(self) -> ComposeResult:
        with Grid(id="pipeline-screen-grid", classes="h-100"):
            
            # Left-hand Pane
            with BorderedContainer(id="pipeline-step-list", title="Pipeline"): 
                
                yield PipelineStepList(self.pipeline)
                yield Button("New Step",
                     id="create-step-btn",
                     classes="w-100",
                     flat=True,
                     variant="primary")
                
            # Right-hand Pane
            with BorderedContainer(id="action-step-config", title="Selected Step"):
                yield ActionStepConfigView(self.pipeline, self.selected_step)

    def on_mount(self) -> None:
        _ = self.query_one("#pipeline-step-list").focus()

    def reload_pipeline(self) -> None:
        """
        Used when resuming the screen. This ensures any actions or other properties of 
        the pipeline which have been edited in other screens reflect the changes made.
        """
        print("Reload pipeline...")
        # Update the data contained within the currently selected step
        self._load_pipeline()  
        if self.selected_step is not None:
            self.selected_step = next(step for step in self.pipeline.steps 
                                      if step.internal_id == self.selected_step.internal_id)
        
        # TODO: We can be more precise about this. We can get away with not updating
        # every single thing ALL the time (however there are circumstances where we do need to!)
        graph = self.query_exactly_one(PipelineStepList)
        _ = self.run_worker(graph.render_steps_debounced())
        _ = self.run_worker(self.build_ui())

    def _load_pipeline(self) -> None:
        res = self.pipeline_store.load(self.filename)
        if res is None:
            self.notify("Failed to load Pipeline file.", severity="error")
            return
        
        self.pipeline = res;

    def action_go_back(self):
        _ = self.post_message(ModeRouter.Pop())

    @on(FileSavedAs)
    def on_file_saved_as_received(self, event: FileSavedAs) -> None:
        self.filename = event.new_file_name

    @on(DataChanged)
    def on_data_changed_received(self, event: DataChanged) -> None:
        src = getattr(event, "source", "Unknown")
        _ = self.run_worker(self._save_file(src))

        if (isinstance(event, ActionStepBasicConfig.TitleChanged) or
            isinstance(event, ActionStepBasicConfig.DependencyChanged)):
            print("on_data_changed_received why?", event)
            graph = self.query_exactly_one(PipelineStepList)
            _ = self.run_worker(graph.render_steps_debounced())
        
    @on(PipelineStepListItem.Selected)
    def on_step_selected(self, event: PipelineStepListItem.Selected):
        self.selected_step = event.step
        _ = self.run_worker(self.build_ui())

    @on(ActionSelection.TemplateChanged)
    def on_action_template_changed(self, event: ActionSelection.TemplateChanged):
        _ = self.run_worker(self.build_ui())

    @on(Button.Pressed, "#create-step-btn")
    def on_create_step_btn_pressed(self, event: Button.Pressed):
        self.action_new_step()

    def action_new_step(self):
        print("action_new_step")
        self.pipeline.steps.append(ActionStep())
        _ = self.run_worker(self._save_file("Step Added"))
        graph = self.query_exactly_one(PipelineStepList)
        _ = self.run_worker(graph.render_steps_debounced())

    async def build_ui(self) -> None:
        view = self.query_exactly_one(ActionStepConfigView)
        view.step = self.selected_step

    @debounce(0.25)
    async def _save_file(self, source: str) -> None:
        print("Saving pipeline, source: ", source)
        self.pipeline_store.save(self.pipeline, self.filename)
    
