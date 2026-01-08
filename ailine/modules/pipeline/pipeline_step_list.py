from typing import override
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Container, VerticalScroll
from textual.events import Focus, Mount
from textual.message import Message
from textual.widgets import Label

from ailine.common.utils import debounce
from ailine.core.pipeline.models import ActionStep, Pipeline
from ailine.ui.generic.route import DataChanged


# TODO: Convert this to use our KeyedContainer thing to reduce flickering...


class PipelineStepListItem(Container):
    """
    Renders an ActionStep in the following style:
    ```
    ╭─────────────────────────╮
    │ Generate English        │
    │ TransformAction         │
    │ needs: German           │
    ╰─────────────────────────╯
    ```
    """
    class Selected(Message):
        step: ActionStep | None
        def __init__(self, step: ActionStep | None):
            self.step = step
            super().__init__()

    
    pipeline: Pipeline
    step: ActionStep

    _selected: bool # Track internally so we can keep highlighted while editing

    @property
    def selected(self) -> bool:
        return self._selected
    
    @selected.setter
    def selected(self, value: bool):
        self._selected = value
        if value:
            self.add_class("selected")
        else:
            self.remove_class("selected")

    def __init__(self, pipeline: Pipeline, step: ActionStep, selected: bool):
        self.can_focus = True
        super().__init__()
        self.pipeline = pipeline
        self.step = step
        # self._dont_raise_focus = False
        if selected:
            self.selected = selected 
        
    @override
    def compose(self) -> ComposeResult:

        lbl_text = "Awaiting config"
        if self.step.action is not None and self.step.action.filename != "":
            lbl_text = self.step.action.filename

        yield Label(self.step.title)
        yield Label(lbl_text,
                    classes="config-text")
        
        dependencies = self.depends_on()
        if dependencies is not None:
            yield Label(f"Needs: {dependencies}", classes="dependency-list") 

    @override
    def _on_focus(self, event: Focus) -> None:
        self.selected = True
        _ = event.stop()
        _ = self.post_message(self.Selected(self.step))

    def depends_on(self) -> str | None:
        if len(self.step.depends_on) == 0:
            return None 
        
        step_dict = {x.internal_id: x for x in self.pipeline.steps}
        deps: list[str] = []

        for step_id in self.step.depends_on:
            deps.append(step_dict[step_id].title)
        
        return ", ".join(deps)
        

class PipelineStepList(VerticalScroll):
    """
    Renders Steps within a Pipeline in order of dependencies.
    This is (somewhat) a placeholder until a more developed graph/workflow UI can be 
    written. 
    """
    pipeline: Pipeline
    selected_step: ActionStep | None

    class StepDeleted(DataChanged): ...

    BINDINGS = [
        Binding("ctrl+d", "delete_step", "Delete step"),
    ]

    def __init__(self, pipeline: Pipeline):
        super().__init__()
        self.pipeline = pipeline
        self.selected_step = None
        self.can_focus = False

    @override
    def _on_mount(self, event: Mount) -> None:
        self.render_steps()

    def render_steps(self):
        items: list[PipelineStepListItem] = []
        for step in self.pipeline.steps:
            items.append(PipelineStepListItem(
                self.pipeline, 
                step, 
                step.internal_id == self.selected_step.internal_id if self.selected_step is not None else False))

        _ = self.remove_children()
        _ = self.mount_all(items)

    @debounce(0.2)
    async def render_steps_debounced(self):
        self.render_steps()

    @on(PipelineStepListItem.Selected)
    def on_item_selected(self, event: PipelineStepListItem.Selected) -> None:
        self.selected_step = event.step
        self.unhighlight_except(event.step)
        
    def action_delete_step(self):
        
        if self.selected_step is None:
            return

        # Remove step from pipeline data
        self.pipeline.steps.remove(self.selected_step)

        # Remove step widget from UI
        step_widgets = list(self.query(PipelineStepListItem))
        for step in step_widgets:
            if step.has_focus:
                _ = step.remove()

        _ = self.post_message(DataChanged())

        if len(self.pipeline.steps) > 0:
            self.selected_step = self.pipeline.steps[0]
            self.set_underlying_step(self.selected_step)
        else:
            self.selected_step = None

        _ = self.post_message(PipelineStepListItem.Selected(self.selected_step))
    
    def set_underlying_step(self, step_item: ActionStep | None):
        self.selected_step = step_item
        if self.selected_step is None:
            return
        
        # Remove 'selected' from item
        items = list(self.query(PipelineStepListItem))
        self.unhighlight_except(step_item)
            
        # Grab all list item widgets and focus on a new one
        items = list(self.query(PipelineStepListItem))
        now_selected = next((
            item for item in items 
            if item.step.internal_id == self.selected_step.internal_id), 
            None)
        if now_selected is None:
            return
        
        _ = now_selected.focus()

    def unhighlight_except(self, step_item: ActionStep | None):
        # Remove 'selected' from item
        items = list(self.query(PipelineStepListItem))
        for item in items:
            item.selected = item.step == step_item



 