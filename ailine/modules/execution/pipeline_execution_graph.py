import asyncio
from typing import cast, final, override
from textual.reactive import reactive
from textual.app import ComposeResult
from textual.containers import Container, Grid, Horizontal, VerticalScroll
from textual.widgets import Label, Static
from textual.worker import Worker

from ailine.common.services import Services
from ailine.common.utils import fmt_percent, ms_to_duration
from ailine.core.pipeline.context import QueueNodeExecutionContext
from ailine.core.pipeline.models import level_order_sort

from ailine.core.queue_node.protocols import NodeState
from ailine.core.run.models import QueueNodeProcessState
from ailine.modules.execution.shared import STATES, NodeStatusLabel, NodeStatusSymbol
from ailine.ui.generic.keyed_container import Keyed, KeyedContainer
from ailine.ui.generic.misc import NvRepeat
from ailine.ui.generic.progress_bar import NvProgressBar

# TODO: Pull this from DB
MET_STATES: set[NodeState] = set[NodeState](["finished", "skipped"])

@final
class _DependencyRow(Container):
    """
    Render a list of unmet dependencies for the given node. If there are no dependencies
    it will be invisible.

    ```
    └─ needs: Prepare Deploy ▶, Test:Unit ▶, Test:E2E ▶
    ```
    """

    dependencies: set[int]
    node_siblings = reactive[list[QueueNodeProcessState]]([])

    def __init__(self, dependencies: list[int], node_siblings: list[QueueNodeProcessState]):
        super().__init__()
        self.dependencies = set(dependencies)
        self.node_siblings = node_siblings
        self.visible = self.has_unmet_dependencies()

    # def on_mount(self):
    #     self.call_after_refresh(lambda: self.update_data(self.node_siblings))
    @override
    def compose(self) -> ComposeResult:
        yield Label("  ·─", classes="branch")
        yield Label(" needs: ")
        yield Label(self._unmet_deps_str(), classes="deps-list")

    def watch_node_siblings(self, new_value: list[QueueNodeProcessState]):
        self.update_data(new_value)

    def update_data(self, data: list[QueueNodeProcessState]) -> None:
        self.node_siblings = data
        if not self.is_mounted:
            return

        unmet_deps = self._unmet_deps()

        if len(unmet_deps) == 0:
            self.visible = False
            self.styles.height = 0
            return

        self.visible = True
        self.styles.height = 1
        deps_list = self.query_exactly_one(".deps-list", Label)
        info = [f"{dep.title} {STATES[dep.state][0]}" for dep in unmet_deps]
        deps_list.update(', '.join(info))

    def _unmet_deps_str(self):
        unmet_deps = self._unmet_deps()

        if len(unmet_deps) == 0:
            self.visible = False
            self.styles.height = 0
            return ""

        info = [f"{dep.title} {STATES[dep.state][0]}" for dep in unmet_deps]
        return ', '.join(info)

    def has_unmet_dependencies(self) -> bool:
        return len(self._unmet_deps()) > 0;

    def _unmet_deps(self) -> list[QueueNodeProcessState]:
        unmet_deps: list[QueueNodeProcessState] = []
        for sibling in self.node_siblings:
            if self._is_unmet(sibling):
                unmet_deps.append(sibling)
        return unmet_deps

    def _is_unmet(self, sibling: QueueNodeProcessState) -> bool:
        is_dependency = sibling.id in self.dependencies
        unmet = is_dependency and sibling.state not in MET_STATES
        return unmet


@final
class _CurrentChildActivityRow(Container):
    """
    Renders a minimal amount of text regarding the current state of children processing.
    Essentially just used to ensure the user that yes, something is happening!
    """
    root_node: QueueNodeProcessState
    child_nodes: list[QueueNodeProcessState]

    _ctx: QueueNodeExecutionContext
    _poll_func: Worker[object] | None
    _label: Label | None


    def __init__(self,
                 root_node: QueueNodeProcessState):
        super().__init__()
        self.root_node = root_node
        self.child_nodes = []

        self._ctx = Services.get(QueueNodeExecutionContext)
        self._poll_func = None
        self._label = None

        self.display = False
        self.classes="text-muted"


    @override
    def compose(self) -> ComposeResult:
        self._label = Label("")
        yield Label("  ↳ processing ", classes="activity-indicator")
        yield Label("")
        yield self._label

    def on_mount(self):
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
            if self._is_mounted:
                await self.update_current_activity()

            await asyncio.sleep(1.0)

    async def update_current_activity(self) -> None:
        """Initiates a cascading update of the graph from the root node down."""
        assert self.root_node is not None and self.root_node.id is not None
        if self._label is None:
            return

        async def _fetch_data():
            if self.root_node.id is None:
                return cast(list[QueueNodeProcessState], [])

            async with self._ctx:
                child_nodes = await self._ctx.children_of_target_selective(
                        self.root_node.id, 3, ["in_progress"])
                return child_nodes

        try:
            # Shield prevents cancellation from interrupting the DB transaction
            self.child_nodes = await asyncio.shield(_fetch_data())
        except asyncio.CancelledError:
            # This can happen if the user is RAPIDLY switching between Runs. Just ignore.
            return

        if len(self.child_nodes) == 0:
            self.display = False
            return

        self.display = True
        activity_str = ', '.join([node.title for node in self.child_nodes])[:70] + "..."
        self._label.update(f"[{self.root_node.active_processes}]: {activity_str}")


class _NodeProcessRowData(Keyed):
    node: QueueNodeProcessState
    node_siblings: list[QueueNodeProcessState]

    def __init__(self, node: QueueNodeProcessState, siblings: list[QueueNodeProcessState]):
        self.node = node
        self.node_siblings = siblings

    @property
    @override
    def key(self) -> str | int:
        return str(self.node.id)


@final
class _NodeProcessRow(Container):
    """
    Renders a given nodes progress in bar format, along with some additional information
    such as overall progress and time remaining.
    ```
    ▶ Prepare Deploy          ████████████████░░░░░░░░░░░░░░░░░░░░░░   40%     ~45s
    ```
    """
    data: _NodeProcessRowData
    ctx: QueueNodeExecutionContext
    expanded: bool
    _poll_func: Worker[None] | None

    def __init__(self, data: _NodeProcessRowData):
        super().__init__()
        self.data = data
        self.ctx = Services.get(QueueNodeExecutionContext)

        self.expanded = False
        self._poll_func = None

    @override
    def _on_unmount(self) -> None:
        if self._poll_func:
            self._poll_func.cancel();

        return super()._on_unmount()

    @override
    def compose(self) -> ComposeResult:

        self.status_symbol = NodeStatusSymbol(self.data.node.state)
        self.title_label = Label(self.data.node.title, classes="title ph-2")
        self.progress_bar = NvProgressBar(self.data.node.fractional_completion)
        self.percent_label = Label(fmt_percent(self.data.node.fractional_completion), classes="percent text-center")
        self.time_remaining_label = Label(self.fmt_remaining(self.data.node.estimated_time_remaining_ms), classes="duration")
        self.dependency_row = _DependencyRow(self.data.node.depends_on, self.data.node_siblings)
        self.child_activity_row = _CurrentChildActivityRow(self.data.node)

        with Horizontal(classes="row-grid"):
            with Horizontal():
                yield self.status_symbol
                yield self.title_label
            yield self.progress_bar
            yield self.percent_label
            yield self.time_remaining_label

        if self.dependency_row.has_unmet_dependencies():
            yield self.dependency_row

        # TODO: In future, possibly allow expansion of child nodes. This currently works
        # but is very janky, with child node count changing rapidly and throwing the
        # entire graph out of control. A more tailored solution is required.
        # Will never be expanded by default.
        # yield _NodeChildren(self.data.node, limit_children=True)
        yield self.child_activity_row

    def update_data(self, data: _NodeProcessRowData) -> None:
        if not self.is_mounted:
            return

        self.status_symbol.state = data.node.state
        self.progress_bar.percent = data.node.fractional_completion
        self.percent_label.update(fmt_percent(data.node.fractional_completion))
        self.time_remaining_label.update(self.fmt_remaining(data.node.estimated_time_remaining_ms))
        self.dependency_row.node_siblings = data.node_siblings
        self.data = data
        self.child_activity_row.root_node = data.node

    def fmt_remaining(self, ms: int | None) -> str:
        if ms is None:
            return "~"

        return ms_to_duration(ms)


class _NodeProcessGroupData(Keyed):
    level: int
    row_data: list[_NodeProcessRowData]

    @property
    @override
    def key(self) -> str | int:
        return self.level

    def __init__(self, level: int, data: list[_NodeProcessRowData]):
        self.level = level
        self.row_data = data


class _NodeProcessGroup(Container):
    """
    Renders a grouping of QueueNodes which are at the same calculated dependency level.
    Dependency level does not imply they all have the same dependencies - it is a
    rough grouping.
    """
    data: _NodeProcessGroupData
    kc: KeyedContainer[_NodeProcessRowData, _NodeProcessRow]

    def __init__(self, data: _NodeProcessGroupData):
        super().__init__()
        self.data = data

    @override
    def compose(self) -> ComposeResult:
        self.kc =  KeyedContainer[_NodeProcessRowData, _NodeProcessRow](
            widget_factory=_NodeProcessRow,
            initial_data=self.data.row_data)

        yield self.kc

    def update_data(self, data: _NodeProcessGroupData):
        _ = self.run_worker(self.kc.update(data.row_data))


class _NodeChildren(Container):
    """Renders some/all of the children of the supplied node."""

    root_node: QueueNodeProcessState
    child_nodes: list[QueueNodeProcessState]
    ctx: QueueNodeExecutionContext

    limit_children: bool
    reserve_height: int

    kc: KeyedContainer[_NodeProcessGroupData, _NodeProcessGroup]
    _poll_func: Worker[object] | None

    def __init__(self,
                 root_node: QueueNodeProcessState,
                 limit_children: bool = False):
        super().__init__()
        self.root_node = root_node
        self.child_nodes = []
        self.ctx = Services.get(QueueNodeExecutionContext)
        self.limit_children = limit_children
        self.reserve_height = 1
        self._poll_func = None

    @override
    def compose(self) -> ComposeResult:
        self.kc = KeyedContainer[_NodeProcessGroupData, _NodeProcessGroup](
            widget_factory=_NodeProcessGroup)
        yield self.kc

    def on_mount(self):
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
            if self._is_mounted:
                await self.update_graph_cascade()

            await asyncio.sleep(1.0)

    async def update_graph_cascade(self) -> None:
        """Initiates a cascading update of the graph from the root node down."""
        assert self.root_node is not None and self.root_node.id is not None

        # Get new information
        async with self.ctx:
            if self.limit_children:
                self.child_nodes = await self.ctx.children_of_target_selective(
                    self.root_node.id,
                    10,
                    ["in_progress"])
            else:
                self.child_nodes = await self.ctx.children_of_target(self.root_node.id)

        # Group nodes into levels based on (roughly) when their dependencies will
        # be met.
        levels = level_order_sort(self.child_nodes, lambda n: str(n.id))
        all_groups: list[_NodeProcessGroupData] = []
        for i, level in enumerate(levels):
            group: list[_NodeProcessRowData] = []
            for node in level:
                group.append(_NodeProcessRowData(node, self.child_nodes))
            all_groups.append(_NodeProcessGroupData(i, group))

        await self.kc.update(all_groups)

@final
class PipelineExecutionGraphHeader(Container):

    root_node = reactive[QueueNodeProcessState | None](None)

    def __init__(self, root_node: QueueNodeProcessState):
        super().__init__()
        self.root_node = root_node
        self.child_nodes = []
        self.ctx = Services.get(QueueNodeExecutionContext)

    @override
    def compose(self) -> ComposeResult:
        assert self.root_node is not None
        with Grid():
            with Horizontal():
                yield Label("Execution: ", classes="text-disabled")
                yield Label(f"{self.root_node.title}", classes="execution-title")
                yield NodeStatusLabel(self.root_node.state)
            with Horizontal(classes="justify-end"):
                yield Label("Overall:")
                yield Label(" ", classes="execution-state")
                yield Label(fmt_percent(self.root_node.fractional_completion), classes="execution-percent")
        yield NvRepeat("─", classes="text-disabled")

    def watch_root_node(self):
        self.render_header()

    def render_header(self):
        if not self.is_mounted or self.root_node is None:
            return

        pct = self.query_exactly_one(".execution-percent", Label)
        pct.update(fmt_percent(self.root_node.fractional_completion))

        st = self.query_exactly_one(NodeStatusLabel)
        st.state = self.root_node.state


class PipelineExecutionGraphFooter(Container):
    """
    Renders a basic foot with a legend for the most common node states, as well as
    a small amount of informational text.
    """
    def __init__(self):
        super().__init__()

    @override
    def compose(self) -> ComposeResult:
        yield NvRepeat("─", classes="text-disabled")
        with Horizontal():
            with Horizontal(classes="h-gap-2 text-disabled"):
                yield NodeStatusLabel("pending")
                yield NodeStatusLabel("in_progress")
                yield NodeStatusLabel("finished")
                yield NodeStatusLabel("failure")
            # yield Label("Click title to expand/collapse", classes="text-disabled")


class PipelineExecutionGraph(Container):
    """
    Renders a view of the current state of the pipeline (root node) and its child
    processes. Displays progress, dependencies, and estimate time remaining.

    ```
    Pipeline: ci-main #1234                                        Overall: ▶ 50%
    ═══════════════════════════════════════════════════════════════════════════════

    ✓ Build                   ██████████████████████████████████████  100%   2m 34s
    ▶ Prepare Deploy          ████████████████░░░░░░░░░░░░░░░░░░░░░░   40%     ~45s
    ▶ Test:Unit               ██████████░░░░░░░░░░░░░░░░░░░░░░░░░░░░   25%      ~4m
    ▶ Test:E2E                ██████████████████████████████░░░░░░░░   75%     ~1m

    ○ Deploy                  ░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░    0%  blocked
    └─ needs: Prepare Deploy ▶, Test:Unit ▶, Test:E2E ▶

    ───────────────────────────────────────────────────────────────────────────────
    ✓ done    ▶ running    ○ pending    ✗ failed         Click title expand/collapse
    ```
    """
    root_node: reactive[QueueNodeProcessState | None] = reactive(None)
    child_nodes: list[QueueNodeProcessState]

    ctx: QueueNodeExecutionContext

    _poll_func: Worker[object] | None

    def __init__(self, root_node: QueueNodeProcessState):
        super().__init__()
        self.root_node = root_node
        self.child_nodes = []
        self.ctx = Services.get(QueueNodeExecutionContext)
        self._poll_func = None

    def on_mount(self):
        def _init_polling():
            if self._poll_func is not None:
                self._poll_func.cancel()

            self._poll_func = self.run_worker(self.polling_loop)

        _ = self.call_after_refresh(_init_polling)

    @override
    def _on_unmount(self) -> None:
        if self._poll_func:
            self._poll_func.cancel()

        return super()._on_unmount()

    @override
    def compose(self) -> ComposeResult:
        if self.root_node is None:
            return Static("") # This should never happen

        with VerticalScroll(classes="h-100"):
            yield PipelineExecutionGraphHeader(self.root_node)
            with Container(classes="h-100"):
                yield _NodeChildren(self.root_node)
            yield PipelineExecutionGraphFooter()

    def watch_root_node(self):
        if not self.is_mounted:
            return

        assert self.root_node is not None

        header = self.query_exactly_one(PipelineExecutionGraphHeader)
        children = self.query_exactly_one(_NodeChildren)

        header.root_node = self.root_node
        children.root_node = self.root_node

        header.render_header()

        # TODO: Would be nice for the _NodeChildren to show a loading icon until data is
        # ready to display. This would 'eliminate' the remaining flicker.
        _ = self.run_worker(children.update_graph_cascade)

    async def polling_loop(self) -> None:
        while True:
            if self.is_mounted:
                await self.update_graph_cascade()

            await asyncio.sleep(1.0)

    async def update_graph_cascade(self) -> None:
        assert self.root_node is not None and self.root_node.id is not None

        async def _fetch_data():
            assert self.root_node and self.root_node.id is not None
            async with self.ctx:
                root = await self.ctx.target_summary(self.root_node.id)
                children = await self.ctx.children_of_target(self.root_node.id)
                return root, children

        try:
            # Shield prevents cancellation from interrupting the DB transaction
            self.root_node, self.child_nodes = await asyncio.shield(_fetch_data())
        except asyncio.CancelledError:
            # This can happen if the user is RAPIDLY switching between Runs. Just ignore.
            return

        header = self.query_exactly_one(PipelineExecutionGraphHeader)
        header.root_node = self.root_node

