from ailine.common.context_base import ContextBase
from ailine.common.database import for_in_clause
from ailine.common.services import Services
from ailine.core.pipeline.models import Pipeline
from ailine.core.pipeline.store import PipelineStore
from ailine.core.plugin_manager import PluginManager

from ailine.core.queue_node.protocols import NodeState, QueueNodeAbstract, QueueNodeContextProtocol
from ailine.core.run.models import QueueNodeProcessState, PipelineNode, StepNode


class QueueNodeExecutionContext(ContextBase[QueueNodeAbstract]):

    _ctx: QueueNodeContextProtocol

    _plugin_manager: PluginManager
    _pipeline_store: PipelineStore

    def __init__(self):
        super().__init__(QueueNodeAbstract)
        self._ctx = Services.get(QueueNodeContextProtocol)
        self._plugin_manager = Services.get(PluginManager)
        self._pipeline_store = Services.get(PipelineStore)

    async def execute_pipeline(
            self,
            pipeline: Pipeline,
            custom_title: str | None = None) -> QueueNodeProcessState:
        """Executes the specified Pipeline."""

        custom_title = pipeline.filename if custom_title is None else custom_title

        # Create the root node (Pipeline)
        async with self._ctx:
            root_node = PipelineNode(
                title=custom_title,
                root_id=None, # type: ignore
                node_type="pipeline-node",
                data=pipeline,
                state="pending",
                children_total=len(pipeline.steps),
                children_deps_pass=0,
                children_deps_fail=0
            )

            root_node = await self._ctx.create(root_node)
            assert root_node is not None and root_node.id is not None
            root_node.root_id = root_node.id
            await self._ctx.update(root_node)

            # For every step within the pipeline insert a StepNode
            step_nodes: list[StepNode] = []
            for transform_step in pipeline.steps:
                step_node = StepNode(
                    root_id=root_node.id,
                    title=transform_step.title,
                    parent_id=root_node.id,
                    node_type="step-node",
                    data=transform_step,
                    state="waiting",
                    children_total=None,    # Unknown at this stage
                    children_deps_pass=0,
                    children_deps_fail=0
                )

                step_node = await self._ctx.create(step_node)
                assert isinstance(step_node, StepNode), "Failed to insert and retrieve StepNode"
                step_nodes.append(step_node)

            # Loop over all steps and retrieve listed dependencies and insert.
            for step in step_nodes:
                # dep is the string ID of the node it depends on
                for dep in step.data.depends_on:
                    match = next((s for s in step_nodes if s.data.internal_id == dep), None)
                    assert match is not None, "Missing stated dependency"
                    assert step.id is not None and match.id is not None
                    await self._ctx.create_dependency(step.id, match.id)

        async with self:
            node_state = await self.target_summary(root_node.id)

        return node_state

    async def query_all_root_node_states(self) -> list[QueueNodeProcessState]:
        """Returns a process summary for all root nodes."""
        res = await self.db.query(
            QueueNodeProcessState,
            """--sql
                SELECT *
                FROM queue_node_process_state
                WHERE parent_id is NULL;
            """)
        return res

    async def children_of_target(self, target_id: int) -> list[QueueNodeProcessState]:
        """Returns a process summary for each child of the target node."""
        res = await self.db.query(
            QueueNodeProcessState,
            """--sql
                SELECT *
                FROM queue_node_process_state
                WHERE parent_id = :target_id;
            """,
            { "target_id" : target_id })
        return res

    async def children_of_target_selective(self,
            target_id: int,
            limit: int,
            states: list[NodeState]) -> list[QueueNodeProcessState]:
        """Returns a process summary for each child of the target node."""

        state_placeholders, state_params = for_in_clause("state", states)
        res = await self.db.query(
            QueueNodeProcessState,
            f"""--sql
                SELECT *
                FROM queue_node_process_state
                WHERE parent_id = :target_id
                  AND state IN({state_placeholders})
                LIMIT :limit ;
            """,
            {
                "target_id" : target_id,
                "limit": limit,
                **state_params
            })
        return res

    async def target_summary(self, target_id: int) -> QueueNodeProcessState:
        """Returns a process summary for the target node, including itself and all descendants."""
        res = await self.db.query_single(
            QueueNodeProcessState,
            """--sql
                SELECT *
                FROM queue_node_process_state
                WHERE id = :target_id;
            """,
            { "target_id" : target_id })
        assert isinstance(res, QueueNodeProcessState)
        return res
