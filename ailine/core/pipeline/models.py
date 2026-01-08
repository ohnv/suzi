import uuid
from dataclasses import asdict, dataclass, field
from typing import Callable, Protocol, override

from ailine.common.serialization import JsonDict, JsonSerializable
from ailine.common.store import StoreModel
from ailine.core.action.models import SourceConfig, TransformAction
from ailine.core.plugin_interface.datasource_provider_plugin import OrderDirection


@dataclass
class BatchConfig(SourceConfig):

    display_key: str | None = None
    """Simply the key used in the UI to preview a specific items field"""

    sort_key: str | None = None
    order_direction: OrderDirection = "asc"
    start: int | None = None # None == "the beginning"
    end: int | None = None   # None == "the end"

    def is_index_in_batch(self, idx: int, total_items: int) -> bool:
        """Check if index is included in batch range."""
        start = 0 if self.start is None else self.start
        end = total_items - 1 if self.end is None else self.end
        return start <= idx <= end
    
    def set_range(self, start: int | None, end: int | None, total: int) -> None:
        self.start, self.end = self._clamp_batch_range(start, end, total)

    def _clamp_batch_range(self, start: int | None, end: int | None, total: int
                          ) -> tuple[int | None, int | None]:
        """Enforce invariants: Clamp and swap if invalid."""
        clamped_start = max(0, start) if start is not None else None
        clamped_end = min(total - 1, end) if end is not None else None
        if clamped_start is not None and clamped_end is not None and clamped_start > clamped_end:
            clamped_start, clamped_end = clamped_end, clamped_start
        return clamped_start, clamped_end


@dataclass
class ActionStep(JsonSerializable):
    """
    ActionSteps form the basis of a Pipeline. Each step takes a specific action 
    configuration working on a defined batch of data.
    """

    depends_on: list[str] = field(default_factory=lambda: [])
    """Any steps which must be finished before this can start. References internal_id"""

    internal_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    """Used internally to identify steps within the 'depends_on' prop."""

    title: str = ""

    action: TransformAction | None = None
    batch: BatchConfig = field(default_factory=lambda: BatchConfig("", ""))

    @classmethod
    def from_transform(cls, action: TransformAction, title: str) -> "ActionStep":
        return ActionStep(
            title=title, 
            action=action)

    @override
    def to_dict(self):
        data = asdict(self)
        if self.action is not None:
            data["action"] = self.action.to_dict()
        data["batch"] = asdict(self.batch)
        return data

    @override
    @classmethod
    def from_dict(cls, data: JsonDict | None):

        if data is None:
            return None

        data = data.copy()  # Don't modify original
        if data["action"] is not None:
            data["action"] = TransformAction.from_dict(data["action"])
            
        data["batch"] = BatchConfig(**data["batch"])
        return cls(**data)
    
    def change_action(self, action: TransformAction) -> None:
        """Updates action and resets batch config if needed"""      
        self.action = action

@dataclass
class Pipeline(StoreModel):

    internal_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    """Internal ID used if file name is modified to re-link dependant data"""

    steps: list[ActionStep] = field(default_factory=lambda: [])

    @override
    def to_dict(self):
        data = asdict(self)
        data["steps"] = [step.to_dict() for step in self.steps]
        return data

    @override
    @classmethod
    def from_dict(cls, data: JsonDict | None):

        if data is None: 
            return None

        data = data.copy()  # Don't modify original
        data["steps"] = [ActionStep.from_dict(item) for item in data["steps"]]
        return cls(**data)
    
    def from_transform(self, model: TransformAction, file_name: str):
        to_step = ActionStep.from_transform(model, file_name)
        self.steps = [to_step]

def check_step_dependency_validity(steps: list[ActionStep]) -> tuple[bool, str | None]:
    """Check if step dependencies form a valid DAG (Directed Acyclic Graph)."""

    # Note: Some of these scenario's are unlikely (hopefully impossible!) to get into
    # via the UI. However, since this is intended to allow power-users to edit all
    # config files by hand, we need to do more rigorous checks.

    all_steps = {x.internal_id: x for x in steps}
    roots = set([x.internal_id for x in steps if len(x.depends_on) == 0])
    leaves = set([x.internal_id for x in steps if len(x.depends_on) != 0])

    # Check for duplicate internal_ids
    ids = [x.internal_id for x in steps]
    if len(ids) != len(set(ids)):
        duplicates = [id for id in ids if ids.count(id) > 1]
        return False, f"Duplicate step IDs found: {', '.join(set(duplicates))}"
    
    # Check for missing dependencies and self-dependencies
    for step in steps:
        # Self-dependency check
        if step.internal_id in step.depends_on:
            return False, f"Step '{step.internal_id}' depends on itself"
        
        # Missing dependency check
        for dep in step.depends_on:
            if dep not in all_steps:
                return False, f"Step '{step.internal_id}' depends on non-existent step '{dep}'"
    
    def recurse(step: ActionStep, path: list[str]) -> list[str] | None:

        if step.internal_id in roots:
            return None
        
        # Check if we've already visited this node in the current path (cycle detected)
        if step.title in path:

            # Return the cycle: from where it starts repeating to current. This triggers
            # a cascade and quick exit (see 'return cycle' below)
            cycle_start = path.index(step.title)
            return path[cycle_start:] + [step.title]
        
        new_path = path + [step.title]
        
        for dep in step.depends_on:
            cycle = recurse(all_steps[dep], new_path)

            # Break early when a cycle is detected
            if cycle is not None:
                return cycle
        
        return None
    
    try:
        for leaf in leaves:
            cycle = recurse(all_steps[leaf], [])
            if cycle is not None:
                cycle_str = ' -> '.join(cycle)
                return False, f"Cyclic dependency detected in pipeline. {cycle_str}."

    except RecursionError:
        # Fallback in case the cycle is extremely deep
        return False, "Cyclic dependency detected in pipeline."

    return True, None


class HasDependsOnProtocol(Protocol):
    depends_on: list[object]


def level_order_sort[T: HasDependsOnProtocol](
        items: list[T], 
        key_func: Callable[[T], str]) -> list[list[T]]:
    """
    Constructs a reverse dependency graph (e.g. Node A has dependent Node B, Node C),
    and then from the root nodes (zero dependencies), dependencies are "depleted" in
    levels. 
    
    At each level, nodes who have had all dependencies depleted are added to the result 
    list. Any node with remaining dependencies moves on to the next level.
    """
    node_map = { key_func(n): n for n in items }
    
    # Build reverse adjacency
    dependents: dict[str, list[str]] = { key_func(s): [] for s in items}
    for sibling in items:
        for dep_id in sibling.depends_on:
            dependents[str(dep_id)].append(key_func(sibling))
    
    # Track remaining dependency count for each node
    remaining_deps = {key_func(s): len(s.depends_on) for s in items}
    
    # Start with roots
    current_level = [s for s in items if not s.depends_on]
    result: list[list[T]] = []
    
    while current_level:
        result.append(current_level)
        
        next_level: list[T] = []
        for sibling in current_level:
            for dep_id in dependents[key_func(sibling)]:
                remaining_deps[dep_id] -= 1
                if remaining_deps[dep_id] == 0:
                    next_level.append(node_map[dep_id])
        
        current_level = next_level
    
    return result

def level_order_sort_flat[T: HasDependsOnProtocol](
        steps: list[T],
        key_func: Callable[[T], str]) -> list[T]:
    """Flattens a level order sort result"""
    levels = level_order_sort(steps, key_func)
    return [node for level in levels for node in level]