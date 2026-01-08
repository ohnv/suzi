import asyncio
from abc import ABC
from typing import cast, override

from ailine.common.chaos import Chaos
from ailine.common.database import DatabaseSerializationException
from ailine.common.echo import Echo
from ailine.common.services import Services
from ailine.common.utils import time_now_ms
from ailine.core.queue_node.protocols import (
    ProcessChildrenResult,
    QueueNodeAbstract,
    QueueNodeContextProtocol,
    SupportsChildrenAbstract,
    SupportsGatherChildren,
    SupportsRetryAbstract,
)
from ailine.core.queue_node.queue_node import SupportsAction


class SupportsChildren(SupportsChildrenAbstract, ABC):
    
    id: int | None
    
    _echo: Echo
    _context: QueueNodeContextProtocol

    
    MAX_RETRIES: int = 5  # TODO: Pull this from somewhere

    @override
    async def process_children(self) -> ProcessChildrenResult:
        
        child_tasks: list[asyncio.Task[object]] = []

        # PROCESSING CHILDREN
        # 1. ENTER MAIN LOOP
        try:
            while True:

                # 2. Check dependencies and retries and move required waiting nodes into the pending state
                async with self._context as ctx:
                    await ctx.advance_children_state(self.id, self.MAX_RETRIES)    
                
                # 3. Gather all pending items or items which are ready to retry and process them 1 by 1.
                ready_children: list[QueueNodeAbstract] = []
                async with self._context as ctx:
                    ready_children = await ctx.get_ready_children(self.id)

                # a. If there are ZERO children ready for this node, break out. Does 
                # not imply processing is 100% complete
                if len(ready_children) == 0:
                    break

                # TEST: Simulate as if a random child was corrupt in the db
                Services.get(Chaos).maybe( # Test DB corruption
                    exception=DatabaseSerializationException(
                        cast(int, ready_children[0].id), Exception("Random Chaos")))
                
                # Process children according to the concurrency mode.
                mode = self.concurrency_mode()
                if mode == "sequential":
                    await self._process_children_sequential(ready_children)
                elif mode == "async-stream":
                    await self._process_children_parallel_stream(ready_children, child_tasks)
                elif mode == "async-batch":
                    await self._process_children_parallel_batch(ready_children)
                else:
                    raise Exception(f"Unsupported concurrency mode: {mode}")
                
                # Only in sequential mode do we continue to process this specific set of
                # children until done. In all other modes, we break to allow other nodes
                # a chance to process children.
                if mode != "sequential":
                    break
                    
                            
        except DatabaseSerializationException as ex:
            # A serialization error is big news and indicates data corruption. We fail
            # the child entirely when this happens.
            async with self._context as ctx:
                await ctx.fail_node_and_descendants(ex.row_id)

        # Wait for all async tasks to finish streaming (if any)
        results = await asyncio.gather(*child_tasks, return_exceptions=True)
        for result in results:
            if isinstance(result, Exception):
                self._echo.error(result)

        # 5. Return based on the DB calculated value of all child nodes:
        #       - Is every single child node a success? return success
        #       - Is every single child node a failure? return failure
        #       - Is every single child node in an end state, but a mixture of success/fail? return partial
        #       - Are there still nodes in non-end states? return "incomplete"
        async with self._context as ctx:
            child_queue_state = await ctx.calculate_child_queue_state(self.id)
            
        return child_queue_state
      
    async def _process_children_sequential(self, children: list[QueueNodeAbstract]) -> None:
        for child in children:
            task = await self._full_process(child)
            if task is None:
                continue
            
            await task

    async def _process_children_parallel_batch(self, 
        children: list[QueueNodeAbstract]) -> None:

        tasks: list[asyncio.Task[object]] = []
        for child in children:
            task = await self._full_process(child)
            if task is None:
                continue

            tasks.append(task)

        results = await asyncio.gather(*tasks, return_exceptions=True)

        for result in results:
            if isinstance(result, Exception):
                self._echo.error(result)

    async def _process_children_parallel_stream(self, 
        children: list[QueueNodeAbstract], 
        child_tasks: list[asyncio.Task[object]]) -> None:

        for child in children:
            task = await self._full_process(child)
            if task is None:
                continue

            child_tasks.append(task)

    async def _full_process(self, child: QueueNodeAbstract) -> asyncio.Task[object] | None:
        try:
            await self._wait_turn(child)
            task = asyncio.create_task(self._process_child(child))
            return task
        except Exception as ex:
            # This code is only designed to handle a failure within the call to
            # _wait_turn (which also initializes the child etc)
            # _process_child still has its own error and update handling code.
            try:
                await self._handle_act_failure(child, ex)
                async with self._context as ctx:
                    await ctx.update(child)

                await child.cleanup()
            except Exception as ex:
                self._echo.error(f"{child.title}: Fatal exception occurred within parents _full_process finally block. Probably not updated properly...", ex)

            await self._release_rate_lock()
            return None

    async def _wait_turn(self, child: QueueNodeAbstract) -> None:
        """Wait for rate limit, and set in_progress"""
        await self._acquire_rate_lock()

        child.state = "in_progress"
        async with self._context as ctx:
            await ctx.update(child)

        await child.initialize()

    async def _process_child(self, child: QueueNodeAbstract) -> None:
        
        # Process the child, including the 'act' and its children (if any)
        #   a. get the ActResult and ProcessChildrenResult
        try:     

            if isinstance(child, SupportsAction) and not child.has_acted:
                Services.get(Chaos).maybe()
                act_result = await child.safe_act(self) # type: ignore
                
                if act_result == "fail":
                    await self._handle_act_failure(child, Exception("Exception Not Provided."))
                    return  # Don't process children
                elif act_result == "success":
                    await self._handle_act_success(child)

            # Gather (create) child nodes if required.
            if isinstance(child, SupportsGatherChildren) and not child.has_gathered_children:
                children = await child.gather_children()

                # Check that every child returned is valid.
                for node in children:
                    assert isinstance(node, QueueNodeAbstract)
                    assert node.parent_id is child.id # Note sure if this is a good req

                # Update & Insert in bulk.
                child.children_total = len(children)
                child.children_deps_pass = 0
                child.children_deps_fail = 0
                child.has_gathered_children = True
                async with self._context as ctx:
                    await ctx.update(child)
                    for node in children:
                        _ = await ctx.create(node)
            
            # If there are no children to process, continue to next node.
            if not isinstance(child, SupportsChildrenAbstract):
                return
                
            children_result = await child.process_children()
            if children_result == "success":
                child.state = "finished"
                child.end_utc_ms = time_now_ms()
            elif children_result == "partial" or children_result == "failure":
                child.state = "finished_with_errors"
                child.end_utc_ms = time_now_ms()
            elif children_result == "incomplete":
                child.state = "pending"
                
        except Exception as ex:
            # self._echo.debug(f"{child.title}: Unhandled exception encountered during processing. Ex: ", ex)
            await self._handle_act_failure(child, ex)
        finally:
            # Free resources and mark final state.
            try:
                async with self._context as ctx:
                    await ctx.update(child)

                await child.cleanup()
            except Exception as ex:
                self._echo.error(f"{child.title}: Fatal exception occurred within parents _process_child finally block. Probably not updated properly...", ex)

            await self._release_rate_lock()
        
    async def _handle_act_success(self, child_node: QueueNodeAbstract):
        child_node.has_acted = True
        if not isinstance(child_node, SupportsChildrenAbstract):
            child_node.state = "finished"
            child_node.end_utc_ms = time_now_ms()
            
        # Reflect child status in the DB, update parents process %age
        async with self._context as ctx:
            await ctx.update(child_node)
            await ctx.update_parent_stats(self.id, child_node.process_time_ms or 0, child_node.state, 1)
                
    async def _handle_act_failure(self, child: QueueNodeAbstract, ex: Exception):
        if isinstance(child, SupportsRetryAbstract):
            child.retry_or_fail(ex)
        else:
            child.state = "failure"
            child.end_utc_ms = time_now_ms()
            
        async with self._context as ctx:
            if child.state == "failure":
                await ctx.fail_node_and_descendants(child.id)

            await ctx.update_parent_stats(self.id, child.process_time_ms or 0, child.state, 1)
            
            