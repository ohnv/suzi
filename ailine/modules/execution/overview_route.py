import asyncio
from typing import cast, final, override

from textual import on, work
from textual.binding import Binding
from textual.css.query import NoMatches
from textual.reactive import reactive
from textual.app import ComposeResult
from textual.widget import Widget
from textual.widgets import Button, Label, RichLog
from textual.containers import Container, Grid
from textual.worker import Worker

from ailine.common.channel import BroadcastMessage, Channel
from ailine.common.echo import Echo
from ailine.common.serialization import JsonSerializable
from ailine.common.services import Services
from ailine.core.pipeline.models import Pipeline
from ailine.core.pipeline.store import PipelineStore
from ailine.core.queue_node.queue_node import QueueNode
from ailine.modules.execution.execution_list import ExecutionList, ExecutionListItem
from ailine.modules.execution.pipeline_execution_graph import PipelineExecutionGraph
from ailine.ui.generic.distinct_mode import DistinctMode
from ailine.ui.generic.route import Route
from ailine.ui.generic.modals import EnterTitleModal, SelectItemModal
from ailine.ui.generic.containers import BorderedContainer, SelectionPending

from ailine.core.run.rules import pipeline_is_valid
from ailine.core.pipeline.context import QueueNodeExecutionContext
from ailine.core.run.models import QueueNodeProcessState


class ExecutionMode(DistinctMode):
    CSS_PATH = "execution.tcss"

    def __init__(self, contents: Widget):
        super().__init__("tab-run", contents)

    # TODO: listen to 'navigation channel broadcasts to stop actively polling the
    # queue when not on this screen.


# The overall 1-page (for now) 'Run' route.
class ExecutionRoute(Route):

    executions: list[QueueNodeProcessState]
    context: QueueNodeExecutionContext

    def __init__(self):
        super().__init__()
        self.executions = []
        self.context = Services.get(QueueNodeExecutionContext)

    @property
    @override
    def title(self) -> str:
        return "run-overview"

    @override
    def compose(self) -> ComposeResult:
        with Grid():
            yield _LeftPane()
            yield _RightPane()
            yield _RawLog()

    @on(ExecutionListItem.Selected)
    def on_execution_selected(self, event: ExecutionListItem.Selected):
        rp = self.query_exactly_one(_RightPane)
        rp.root_node = event.item


@final
class _LeftPane(BorderedContainer):

    BINDINGS = [
        Binding("ctrl+a", "new_run", "New run", show=True),
    ]

    executions: list[QueueNodeProcessState]
    _poll_func: Worker[object] | None

    def __init__(self):
        super().__init__(title="Runs")
        self.run_context = Services.get(QueueNodeExecutionContext)
        self.executions = []
        self.classes="h-100"
        self.can_focus = False
        self._poll_func = None

    @override
    def compose(self) -> ComposeResult:
        yield ExecutionList()
        yield Button("New Run",
                     id="create-run",
                     classes="w-100",
                     flat=True,
                     variant="primary")

    def on_mount(self) -> None:
        def _init_polling():
            self._poll_func = self.run_worker(self.polling_loop)

        _ = self.call_after_refresh(_init_polling)

    @override
    def _on_unmount(self) -> None:
        if self._poll_func:
            self._poll_func.cancel();

        return super()._on_unmount()

    async def polling_loop(self) -> None:
        while True:
            if self.is_mounted:
                await self.load_run_list()

            await asyncio.sleep(1.0)

    async def load_run_list(self):

        # TODO: We need to be able to filter... waiting, pending, archived etc.
        # Maybe after a certain amount of time (couple days) executions get moved
        # into an archive or something
        async def _fetch_data():
            async with self.run_context as ctx:
                executions = await ctx.query_all_root_node_states()
                return executions

        try:
            self.executions = await asyncio.shield(_fetch_data())
        except asyncio.CancelledError:
            return

        list_ui = self.query_exactly_one(ExecutionList)
        await list_ui.render_items(self.executions)

    def action_new_run(self) -> None:
        _ = self.run_worker(self.create_new_run)

    @work()
    @on(Button.Pressed, "#create-run")
    async def on_create_on_pressed(self):
        await self.create_new_run()

    async def create_new_run(self) -> None:
        store = Services.get(PipelineStore)
        list = store.load_all()

        pipeline = await self.app.push_screen_wait( # type: ignore
            SelectItemModal("Select Pipeline", list, "filename"))

        # No pipeline selected, assume this was intentional
        if pipeline is None:
            return

        if not isinstance(pipeline, Pipeline):
            self.notify("Invalid pipeline selected", severity="warning")
            return

        # Validate pipeline. Show errors if there are any.
        valid, errors = pipeline_is_valid(pipeline)
        if valid is False:
            self.notify(
                f"Selected Pipeline is invalid. Issues identified: {(', ').join(cast(list[str], errors))}")
            return

        # Ask user for a custom title for this run (since pipelines can vary)
        custom_title = await self.app.push_screen_wait( # type: ignore
            EnterTitleModal("Enter custom title or leave as-is", pipeline.filename))

        # Pipeline is valid. Execute it!
        node_state = await self.run_context.execute_pipeline(pipeline, custom_title)
        await self.load_run_list()
        exec_list = self.query_exactly_one(ExecutionList)
        exec_list.selected_item = node_state


class _RightPane(BorderedContainer):

    root_node: reactive[QueueNodeProcessState | None] = reactive(None)
    execution_context: QueueNodeExecutionContext

    def __init__(self):
        super().__init__(title="Overview")
        self.root_node = None
        self.execution_context = Services.get(QueueNodeExecutionContext)

    @override
    def compose(self) -> ComposeResult:
        if self.root_node is None:
            yield SelectionPending(Label("Select an item to see an overview"))
            return

        yield PipelineExecutionGraph(self.root_node)

    def watch_root_node(self):
        if not self.is_mounted:
            return

        # 1. If the node is NULL,
        #   1.a. If SelectionPending is already present, just leave it
        #   1.b. If SelectionPending does NOT exist, remove the PipelineExecutionGraph
        #        and insert a selectionPending in its place.
        if self.root_node is None:
            try:
                # If this succeeds, we just leave it as-is
                sp = self.query_exactly_one(SelectionPending)
            except NoMatches:
                pxg = self.query_exactly_one(PipelineExecutionGraph)
                _ = pxg.remove()
                _ = self.mount(SelectionPending(Label("Select an item to see an overview")))
        else:
            # 2. If the node is NOT null,
            #   2.a. If PipelineExecutionGraph is present, update it
            #   2.b. If PipelineExecutionGraph is NOT present, remove the SelectionPending and
            #        insert a PipelineExecutionGraph in its place.
            try:
                pxg = self.query_exactly_one(PipelineExecutionGraph)
                pxg.root_node = self.root_node
            except NoMatches:
                sp = self.query_exactly_one(SelectionPending)
                _ = sp.remove()
                _ = self.mount(PipelineExecutionGraph(self.root_node))

@final
class _RawLog(BorderedContainer):
    """Renders a RichLog with the raw log output from the background processing."""

    echo: Echo
    _process_channel: Channel[BroadcastMessage[QueueNode[JsonSerializable]]]

    def __init__(self):
        super().__init__(title="Raw Log")
        self.can_focus = False
        self.can_focus_children = False
        self.echo = Services.get(Echo)
        self._process_channel = Services.get(Channel, "node-processor")
        self._process_channel.listen(self.react_to_broadcast)

    @override
    def compose(self) -> ComposeResult:
        with Container(classes="h-100 justify-center"):
            yield RichLog(max_lines=1000,
                          highlight=False,
                          auto_scroll=True)

    def react_to_broadcast(self, 
            sd: BroadcastMessage[QueueNode[JsonSerializable]], 
            *args: object, 
            **kwargs: object):
        if sd.type == "log":
            self.write_to_log(sd, *args, **kwargs)
        if sd.type == "success":
            assert sd.data is not None
            self.write_to_log(None, f"[{sd.data.title}]: success")

    def write_to_log(self, 
            sd: BroadcastMessage[QueueNode[JsonSerializable]] | None, 
            *args: object, 
            **kwargs: object):
        rich_log = self.query_one(RichLog)
        
        if sd is not None:
            _ = rich_log.write(str(sd.data))

        # Print all positional arguments
        for arg in args:
            _ = rich_log.write(str(arg))

        # Print all keyword arguments
        for key, value in kwargs.items():
            _ = rich_log.write(f"{key}: {value}")
