
from typing import cast, override
from ailine.common.context_base import ContextBase
from ailine.common.sql_import import SQL
from ailine.common.utils import time_now_ms
from ailine.core.queue_node.protocols import NodeState, ProcessChildrenResult, QueueNodeAbstract, QueueNodeContextProtocol
from ailine.core.queue_node.queue_node import QueueNode


class QueueNodeContext(ContextBase[QueueNodeAbstract], QueueNodeContextProtocol):

    def __init__(self):
        super().__init__(QueueNode)

    @override
    async def create_dependency(self, node_id: int, depends_on_id: int) -> None:
        query = """
        INSERT INTO queue_node_dependency (node_id, depends_on_id)
        VALUES (?, ?)
        """
        _ =await self.db.execute(query, (node_id, depends_on_id))

    @override
    async def advance_children_state(self, parent_id: int | None, max_retries: int):

        # Root nodes don't have dependencies but we still want to know how many pending root nodes
        # there are
        parent_id_is = "parent_id = :parent_id" if parent_id is not None else "parent_id IS NULL"

        update_deps_query = f"""--sql
            UPDATE queue_node
            SET state = (
                SELECT CASE
                        WHEN COUNT(deps.depends_on_id) = 0
                            THEN 'pending'
                        WHEN SUM(required_node.state
                            IN ('failure', 'finished_with_errors', 'cancelled', 'parent_failed', 'finalize_failed')) > 0
                            THEN 'cancelled'
                        WHEN SUM(required_node.state
                            IN ('finished', 'skipped')) = COUNT(*)
                            THEN 'pending'
                        ELSE queue_node.state
                        END
                FROM queue_node_dependency deps
                    JOIN queue_node required_node
                    ON required_node.id = deps.depends_on_id
                WHERE deps.node_id = queue_node.id
            )
            WHERE {parent_id_is} AND
                state IN ('waiting', 'interrupted');
        """

        update_retry_query = f"""--sql
            UPDATE queue_node
            SET state = 'pending'
            WHERE {parent_id_is}
              AND (state = 'retry'  AND
                   retry_count <= :max_retries AND
                   retry_at_ms < :current_time_ms);
        """

        _ = await self.db.execute(update_deps_query, { "parent_id": parent_id })
        _ = await self.db.execute(update_retry_query, {
            "parent_id": parent_id,
            "max_retries": max_retries,
            "current_time_ms": time_now_ms()
        })

    @override
    async def get_ready_children(self, parent_id: int | None, limit: int = 10) -> list[QueueNodeAbstract]:

        parent_id_is = "parent_id = :parent_id" if parent_id is not None else "parent_id IS NULL"
        query = f"""
            SELECT *
            FROM queue_node
            WHERE {parent_id_is}
              AND state = 'pending'
            LIMIT :limit ;
        """

        res: list[QueueNodeAbstract] = await self.db.query(QueueNode, query, {
            "parent_id": parent_id,
            "limit" : limit
        })

        return res

    @override
    async def update_parent_stats(
            self,
            parent_id: int | None,
            child_process_time_ms: int,
            child_node_state: NodeState,
            active_processes: int) -> None:

        # Don't update master node
        if parent_id is None:
            return

        query_one = """
            UPDATE queue_node
            SET children_deps_pass = children_deps_pass + (SELECT COUNT(*) FROM pass_dep_states WHERE state_code = :node_state),
                children_deps_fail = children_deps_fail + (SELECT COUNT(*) FROM fail_dep_states WHERE state_code = :node_state),
                total_child_process_time_ms = COALESCE(total_child_process_time_ms, 0) + :process_time,
                active_processes = :active_processes
            WHERE id = :parent_id
        """
        _ = await self.db.execute(
            query_one,
            {
                "parent_id" : parent_id,
                "process_time": child_process_time_ms,
                "active_processes": active_processes,
                "node_state": child_node_state
            })

    @override
    async def fail_node_and_descendants(self, parent_id: int  | None):
        if parent_id is None:
            return

        _ = await self.db.execute(
            SQL.root("db_scripts/queue_node/fail_descendants.sql"),
            { "parent_id": parent_id })

    @override
    async def calculate_child_queue_state(self, parent_id: int | None) -> ProcessChildrenResult:

        # Parent node never quits.
        if parent_id is None:
            return 'incomplete'

        query = """
            WITH child_stats AS (
                SELECT COUNT(*)                                                                        AS total,
                    SUM(CASE WHEN pds.state_code IS NOT NULL THEN 1 ELSE 0 END)                        AS passing,
                    SUM(CASE WHEN fds.state_code IS NOT NULL THEN 1 ELSE 0 END)                        AS failing,
                    SUM(CASE WHEN pds.state_code IS NULL AND fds.state_code IS NULL THEN 1 ELSE 0 END) AS other
                FROM queue_node qn
                        LEFT JOIN pass_dep_states pds ON qn.state = pds.state_code
                        LEFT JOIN fail_dep_states fds ON qn.state = fds.state_code
                WHERE qn.parent_id = :parent_id
            )

            SELECT
                COALESCE(
                (SELECT CASE
                        WHEN cs.passing = cs.total
                        THEN 'success'
                        WHEN cs.failing = cs.total
                        THEN 'failure'
                        WHEN (cs.failing + cs.passing) != cs.total
                        THEN 'incomplete'
                        ELSE 'partial'
                    END
                FROM child_stats cs),
                'no_children');
        """

        res = await self.db.query_single_scalar(str, query, {"parent_id": parent_id})
        return cast(ProcessChildrenResult, res)
