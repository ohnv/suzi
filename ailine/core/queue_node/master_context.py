from typing import ClassVar, cast

from ailine.common.context_base import ContextBase
from ailine.core.queue_node.protocols import QueueNodeAbstract


class MasterNodeContext(ContextBase[QueueNodeAbstract]):

    # TODO: Pull these from a Config
    BATCH_SIZE: ClassVar[int] = 5
    MAX_RETRIES: ClassVar[int] = 5

    def __init__(self):
        super().__init__(QueueNodeAbstract)

    async def reset_in_progress(self):
        """
        Resets any runs, steps or records that are currently in the 'in_progress' state
        to instead be in the 'interrupted' state. This indicates that the processing
        of a particular item was interrupted (e.g. the app shut down unexpectedly)
        """
        assert self._transient_db
        await self._transient_db.executescript(
            "UPDATE queue_node SET state = 'interrupted' WHERE state = 'in_progress';"
        )

    async def get_unfinished_node_count(self) -> int:
        """
        Used for testing. Returns every single node in the entire queue which is not in 
        one of the end states.
        """
        query = """--sql
            SELECT COUNT(*)
            FROM queue_node
            WHERE state NOT IN (SELECT state_code FROM end_states);
            """
        return cast(int, await self.db.query_single_scalar(int, query))

