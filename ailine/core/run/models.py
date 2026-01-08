import asyncio
import json
from dataclasses import dataclass
from typing import Self, override

from pydantic import BaseModel

from ailine.common.database import DatabaseSerializableProtocol, SqliteRowDict
from ailine.common.serialization import JsonSerializable
from ailine.common.services import Services
from ailine.core.pipeline.models import Pipeline, ActionStep
from ailine.core.plugin_interface.datasource_provider_plugin import DataSourceItem
from ailine.core.plugin_interface.transform_provider_plugin import TransformProviderPlugin
from ailine.core.plugin_manager import PluginManager
from ailine.core.action.models import TransformAction
from ailine.core.queue_node.protocols import ActResult, ConcurrencyMode, NodeState, QueueNodeAbstract, SupportsGatherChildren
from ailine.core.queue_node.queue_node import QueueNode, SupportsAction, SupportsRetry
from ailine.core.queue_node.queue_node_attributes import SupportsChildren

# TODO: This model file is in a bit of a state atm. It's not really been refactored to use 
# terminology more inline with the more generic nature of the entire program at this point, not to
# mention the fact this is still in the 'run' folder (which is a UI concept but not a code concept
# at this point)

@dataclass
class QueueNodeProcessState(DatabaseSerializableProtocol):
    id: int | None
    parent_id: str | None
    title: str
    state: NodeState

    depends_on: list[int]     # Id's of all deps

    children_total: int | None
    children_deps_pass: int
    children_deps_fail: int

    discrete_completion: float | None
    fractional_completion: float | None

    estimated_time_remaining_ms: int
    active_processes: int

    @override
    @classmethod
    def table_name(cls) -> str:
        raise NotImplementedError

    @override
    @classmethod
    def from_row(cls, sqlite_row: SqliteRowDict) -> Self:
        sqlite_row["depends_on"] = json.loads(sqlite_row["depends_on"] )
        return cls(**sqlite_row)

    @override
    def to_row(self) -> SqliteRowDict:
        raise NotImplementedError()


@dataclass
class TransformNodeData(JsonSerializable):
    """
    Contains data related to an individual instance of a Transformation. How to apply
    it, what it cost, old vs. new values, and so on.
    """
    source_item_id: str
    instruction_text: str

    cost: float | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None

    original_value: str | None = None        # Original value of the field to transform
    transformed_value: str | None = None     # Transformed value (applied or waiting for approval)

    @classmethod
    def from_data_source_item(cls,
                              step: ActionStep,
                              item: DataSourceItem) -> "TransformNodeData":
        assert step.action is not None, "step MUST have valid action"
        converted_instruction = step.action.instruction_for_item(item)

        return TransformNodeData(
            source_item_id=item.id,
            instruction_text=converted_instruction,
            original_value=item.props[step.action.field_to_modify].value or None
        )


class TransformNode(QueueNode[TransformNodeData], SupportsRetry, SupportsAction):

    state: NodeState

    @override
    async def initialize(self) -> None:
        return await super().initialize()

    @override
    async def act(self, parent: QueueNodeAbstract) -> ActResult:
        assert isinstance(parent, StepNode)

        step = parent.data
        assert step.action is not None, "TransformNode MUST have valid action to run"
        assert step.batch is not None, "TransformNode MUST have valid batch to run"

        current_value = await self._current_value(step)
        if step.action.process_mode== "insert" and current_value != "":
            self.state = "skipped"
            return "skip"
        else:
            tp = self._transform_provider(step.action)
            output = await tp.query(self.data.instruction_text, step.action.transform_model_id)

            self._echo.info(f"{self.title}: {output}")

            # Update record with transformed value (as-is)
            self.data.transformed_value = output
            await self._update_data_source(step, output)

        return "success"

    @override
    @classmethod
    def data_type(cls) -> type[JsonSerializable]:
        return TransformNodeData

    @classmethod
    def from_source_item(
            cls,
            display_key: str,
            index: int,
            parent_id: int,
            root_id: int,
            item: DataSourceItem,
            node_data: TransformNodeData) -> TransformNode:
        return TransformNode(
            id=None,
            state="pending",
            root_id=root_id,
            parent_id=parent_id,
            title=item.props[display_key].value or "? MISSING FIELD VALUE ?",
            node_type="transform-node",
            data=node_data,
            queue_index=index,
        )

    async def _current_value(self, step: ActionStep) -> str:
        """Update the underlying item within the datasource"""
        plugins = Services.get(PluginManager)
        datasource = await plugins.get_data_source(step.batch)
        curr = await datasource.get_item_by_id(self.data.source_item_id)
        assert curr is not None
        assert step.action is not None
        return curr.props[step.action.field_to_modify].value

    async def _update_data_source(self, step: ActionStep, output: str):
        """Update the underlying item within the datasource"""
        plugins = Services.get(PluginManager)
        datasource = await plugins.get_data_source(step.batch)

        assert step.action is not None

        new_field_value = self.data.original_value
        if step.action.process_mode == "append-end":
            new_field_value = f"{new_field_value}\n{output}"
        elif step.action.process_mode == "append-start":
            new_field_value = f"{output}\n{new_field_value}"
        else:
            new_field_value = output

        _ = await datasource.update_field_value(
            self.data.source_item_id,
            step.action.field_to_modify,
            new_field_value)

    def _transform_provider(self, transform: TransformAction) -> TransformProviderPlugin[BaseModel]:
        plugins = Services.get(PluginManager)
        tp = plugins.transform_providers.get(transform.transform_provider_id)
        assert tp is not None
        return tp


class StepNode(
    QueueNode[ActionStep],
    SupportsChildren,
    SupportsRetry,
    SupportsGatherChildren):

    _semaphore: asyncio.Semaphore

    @override
    @classmethod
    def concurrency_mode(cls) -> ConcurrencyMode:
        return "async-stream"

    @override
    @classmethod
    def data_type(cls) -> type[JsonSerializable]:
        return ActionStep

    @override
    async def initialize(self) -> None:
        self._semaphore = asyncio.Semaphore(8)
        return await super().initialize()

    @override
    async def gather_children(self) -> list[QueueNodeAbstract]:
        """Gathers all child records and inserts them into the DB"""

        assert self.data.action is not None
        plugins = Services.get(PluginManager)

        # Retrieve required data from Anki
        source = await plugins.get_data_source(self.data.batch)
        step = self.data
        items = await source.get_item_batch(
            step.batch.start,
            step.batch.end,
            str(step.batch.sort_key),
            step.batch.order_direction)

        assert self.id is not None
        assert step.batch.display_key is not None

        # Convert anki data to QueueNode's
        nodes: list[QueueNodeAbstract] = []
        for i, item in enumerate(items):
            node_data = TransformNodeData.from_data_source_item(step, item)
            node = TransformNode.from_source_item(
                step.batch.display_key, i, self.id, self.root_id, item, node_data)
            nodes.append(node)

        return nodes

    @override
    async def _acquire_rate_lock(self) -> None:
        _ = await self._semaphore.acquire()

    @override
    async def _release_rate_lock(self) -> None:
        self._semaphore.release()

@dataclass
class PipelineNode(QueueNode[Pipeline],
                   SupportsChildren,
                   SupportsRetry):

    @override
    @classmethod
    def concurrency_mode(cls) -> ConcurrencyMode:
        return "async-stream"

    @override
    @classmethod
    def data_type(cls) -> type[JsonSerializable]:
        return Pipeline

    @override
    async def initialize(self) -> None:
        self._semaphore: asyncio.Semaphore = asyncio.Semaphore(8)
        return await super().initialize()

    @override
    async def _acquire_rate_lock(self) -> None:
        _ = await self._semaphore.acquire()

    @override
    async def _release_rate_lock(self) -> None:
        self._semaphore.release()
