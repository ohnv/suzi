import json
from typing import ReadOnly, cast, override

from textual import on, work
from textual.app import ComposeResult
from textual.containers import Container, Horizontal, Vertical
from textual.css.query import NoMatches
from textual.reactive import Reactive, reactive
from textual.widget import Widget
from textual.widgets import Button, ContentSwitcher, Label, SelectionList
from textual.widgets.selection_list import Selection

from ailine.common.services import Services
from ailine.core.action.models import TransformAction
from ailine.core.action.store import ActionStore
from ailine.core.pipeline.models import (
    ActionStep,
    Pipeline,
    check_step_dependency_validity,
    level_order_sort_flat,
)
from ailine.modules.pipeline.action_datasource_config import (
    DataSourceAndBatchConfiguration,
)
from ailine.ui.generic.containers import SectionContainer, SelectionPending
from ailine.ui.generic.inputs import NvInput
from ailine.ui.generic.modals import SelectItemModal
from ailine.ui.generic.route import DataChanged
from ailine.ui.shared.action.widgets import (
    TransformInstructionSettings,
    TransformInstructionTextArea,
    TransformProviderSettings,
)


class ActionStepConfigView(Container):
    """Basic ActionStep data including title, load from template, dependencies."""

    pipeline: Pipeline
    step: Reactive[ActionStep | None] = reactive[ActionStep | None](None)

    def __init__(self, pipeline: Pipeline, step: ActionStep | None):
        super().__init__()
        self.pipeline = pipeline
        self.step = step

    @override
    def compose(self) -> ComposeResult:

        if self.step is None:
            yield SelectionPending(
                Label("Select a Step from the list to continue"),
                id="step-pending")
            return
        
        yield self.compose_config_grid(self.step)

    def watch_step(self):

        if not self.is_mounted:
            return

        # Hide or show 'selection pending' display
        pending_ui = self.query_exactly_one("#step-pending", SelectionPending)
        pending_ui.display = self.step is None

        try:

            # Hide the entire grid if no step is selected
            grid_ui = self.query_exactly_one("#action-step-config-grid", Container)
            if self.step is None:
                grid_ui.display = False
                return
            
            # Otherwise display the grid and update its components underlying data
            grid_ui.display = True
            bc = self.query_exactly_one(ActionStepBasicConfig)
            dsbc = self.query_exactly_one(DataSourceAndBatchConfiguration)
            astc = self.query_exactly_one(ActionStepTransformConfig)
            
            bc.step = self.step
            dsbc.step = self.step
            astc.action = self.step.action

        except NoMatches:

            # Somehow we got a new None step even though we've never had a step yet.
            if self.step is None:
                return

            grid = self.compose_config_grid(self.step)
            _ = self.mount(grid)


    def compose_config_grid(self, step: ActionStep) -> Widget:
        return Container(
            ActionStepBasicConfig(self.pipeline, step),
            DataSourceAndBatchConfiguration(step),
            ActionStepTransformConfig(step.action),
            id="action-step-config-grid")

        
class ActionStepBasicConfig(SectionContainer):

    class TitleChanged(DataChanged): ...
    class DependencyChanged(DataChanged): ...

    pipeline: Pipeline
    step: reactive[ActionStep | None] = reactive(None)

    def __init__(self, pipeline: Pipeline, step: ActionStep | None):
        super().__init__(title="Basic Config")
        self.pipeline = pipeline
        self.step = step

    @override
    def compose(self) -> ComposeResult:

        title = self.step.title if self.step is not None else ""

        container = Vertical(
            Vertical(
                Label("Title", classes="input-label"),
                NvInput(title, id="run-title", compact=True)
            ),
            ActionSelection(self.step),
            Vertical(
                SelectionList[int](compact=True)
            ),
            classes="v-gap-1")
        
        yield container
                
    def watch_step(self):

        if not self._is_mounted:
            return

        # Update title
        title = self.step.title if self.step is not None else ""
        run_title = self.query_exactly_one("#run-title", NvInput)
        run_title.value = title

        # Update action selection widget
        action_selection = self.query_exactly_one(ActionSelection)
        action_selection.step = self.step

        # Update dependency selection list
        self.render_selection_list()


    def on_mount(self) -> None:
        sl = cast(SelectionList[str], self.query_exactly_one(SelectionList))
        sl.border_title = "Dependencies"
        self.render_selection_list()

    def render_selection_list(self) -> None:

        items = []
        if self.step is not None:
            deps: set[str] = set(self.step.depends_on)
            items = [
                Selection(step.title, step.internal_id, step.internal_id in deps)
                for step in self.pipeline.steps if step.internal_id != self.step.internal_id
            ]


        sl = cast(SelectionList[str], self.query_exactly_one(SelectionList))
        _ = sl.clear_options()
        _ = sl.add_options(items)

    @on(NvInput.Changed)
    def on_title_changed(self, event: NvInput.Changed):
        if self.step is None:
            return
        
        if self.step.title == event.value:
            return

        self.step.title = event.value
        _ = self.post_message(self.TitleChanged())

    @on(SelectionList.SelectionToggled)
    def on_dependency_changed(self, event: SelectionList.SelectionToggled[str]):
        success = self.update_dependencies()
        if not success:
            _ = event.selection_list.deselect(event.selection)
        else:
            _ = self.post_message(self.DependencyChanged())

    def update_dependencies(self) -> bool:

        if self.step is None:
            return True

        # Check for circular logic, check there are no missing dependencies and so on
        backup = self.step.depends_on.copy()

        sl = cast(SelectionList[str], self.query_exactly_one(SelectionList))
        self.step.depends_on = sl.selected

        (is_valid, error) = check_step_dependency_validity(self.pipeline.steps)
        
        if is_valid is False:
            # Invalid cycle detected, reset to backup and notify user
            self.step.depends_on = backup
            self.notify(f"{error} Ignoring change.", severity="warning")
        else:
            # Dependencies are valid, sort steps based on new deps
            self.pipeline.steps = level_order_sort_flat(self.pipeline.steps, lambda s: s.internal_id)

        return is_valid


class ActionStepTransformConfig(SectionContainer):
    
    action: Reactive[TransformAction | None] = reactive(TransformAction())

    def __init__(self, action: TransformAction | None):
        super().__init__(title="Action Config")
        self.action = action

    @override
    def compose(self) -> ComposeResult:

        initial = ("action-step-transform-config-pending" if self.action is None 
                    else "action-step-transform-config-content")

        yield ContentSwitcher(
            # Pending data - show by default
            SelectionPending(
                Label("Select an Action Template"), 
                       id="action-step-transform-config-pending"),

            # Actual config UI
            Vertical(
                Horizontal(
                    TransformProviderSettings(self.action, disabled=True),
                    TransformInstructionSettings(self.action, disabled=True), 
                    classes="h-auto h-gap-1"),
                Container(
                    TransformInstructionTextArea(self.action, disabled=True),
                    classes="h-100"),
                    id="action-step-transform-config-content"
            ),
            initial=initial
        )

    def watch_action(self):
        if not self._is_mounted:
            return
        
        cs = self.query_exactly_one(ContentSwitcher)
             
        if self.action is None:
            cs.current = "action-step-transform-config-pending"
        else:
            cs.current = "action-step-transform-config-content"

            tps = self.query_exactly_one(TransformProviderSettings)
            tis = self.query_exactly_one(TransformInstructionSettings)
            tit = self.query_exactly_one(TransformInstructionTextArea)

            tps.action = self.action
            tis.action = self.action
            tit.action = self.action

            
class ActionSelection(Container):

    class TemplateChanged(DataChanged): ...

    # TODO: In future will be generic Action rather than need to be a 'TransformAction'
    step: reactive[ActionStep | None] = reactive(None)
    action: TransformAction | None

    BTN_TEXT_SELECTED: ReadOnly[str] = "Change"
    BTN_TEXT_NO_SELECTION: ReadOnly[str] = "Select"

    def __init__(self, step: ActionStep | None):
        super().__init__()
        self.step = step
        self.action = step.action if step is not None else None

    @override
    def compose(self) -> ComposeResult:

        label_title = self.action.filename if self.action is not None else "No Action Selected"
        btn_title = self.BTN_TEXT_NO_SELECTION if self.action is None else self.BTN_TEXT_SELECTED

        with Vertical():
            yield Label("Action Template", classes="input-label")
            yield Label(label_title, classes="text-center", id="action-title-label", markup=False)
            yield Button(btn_title,
                        id="select-action-btn",
                        compact=True,
                        classes="w-100")
            
    def watch_step(self):

        if not self._is_mounted:
            return

        if self.step is None:
            return
        
        self.action = self.step.action
        
        label_title = self.action.filename if self.action is not None else "No Action Selected"
        btn_title = self.BTN_TEXT_NO_SELECTION if self.action is None else self.BTN_TEXT_SELECTED

        self.query_exactly_one("#action-title-label", Label).update(label_title)
        self.query_exactly_one("#select-action-btn", Button).label = btn_title
                
    @work(exclusive=True)
    @on(Button.Pressed, "#select-action-btn")
    async def on_select_action_pressed(self, event: Button.Pressed) -> None:

        assert self.step is not None

        # TODO: Support projects
        action_store = Services.get(ActionStore)
        action_list = action_store.load_all()

        res = await self.app.push_screen_wait( # type: ignore
            SelectItemModal("Select Action", action_list, "filename"))

        # User cancelled selection modal
        if res is None: 
            return
        
        try:
            assert isinstance(res, TransformAction) or isinstance(res.model, Pipeline)
            self.step.change_action(res)
            self.action = res

            # Update local UI
            title_label = self.query_exactly_one("#action-title-label", Label)
            title_label.update(res.filename)

            select_button = self.query_exactly_one(Button)
            select_button.label = self.BTN_TEXT_SELECTED

            _ = self.post_message(self.TemplateChanged())

        except Exception as ex:
            self.notify("Error selecting Action. " + json.dumps(ex))

        
            