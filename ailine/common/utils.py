import asyncio
import random
import time
from collections.abc import Callable
from datetime import timedelta
from functools import cmp_to_key, wraps
from typing import Any, Awaitable, Coroutine

from textual.types import NoSelection, SelectType
from textual.widgets import Select


def truncate(text: str, max_length: int, suffix: str = "...") -> str:
    """
    Returns the original string unless it exceeds a certain size, at which point
    it is truncated 
    """
    if len(text) <= max_length:
        return text
    
    return text[:max_length - len(suffix)] + suffix


def list_to_dict[K, T](key: str, items: list[T]) -> dict[K, T]:
    return { getattr(item, key): item for item in items }


def dict_to_sorted_list[K, V](items: dict[K, V], callback: Callable[[V, V], int]
        ) -> list[V]:
    sorted_items = sorted(items.values(), key=cmp_to_key(callback))
    return sorted_items


def fmt_percent(val: float | int | None) -> str:
    if val is None:
        return "~"
    
    return f"{str(int(val))}%"

def select_to_str(value: SelectType | NoSelection) -> str: # type: ignore
    """
    Converts the selected value of a Textual Select widget into an empty string if 
    required. 
    """
    return "" if value == Select.BLANK else str(value)

def time_now_ms() -> int: 
    return int(time.time() * 1000)

def ms_to_duration(ms: int) -> str:
    """Returns the duration in hh:mm:ss format."""
    delta = timedelta(milliseconds=ms)
    total_seconds = int(delta.total_seconds())
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    seconds = total_seconds % 60
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

async def jitter(min: float = 0.01, max: float = 0.02):
    """Sleep for a randomized amount"""
    await asyncio.sleep(random.uniform(min, max))

def chain(*methods: Coroutine) -> asyncio.Task[Any]:
    """
    Allows you to chain multiple asynchronous functions together within a synchronous
    context, returning a single Task which you can then place an `add_done_callback` on.

    Usage:
    ```
    task = chain(self.finalize(), self.post_finalize())
    task.add_done_callback(print("chained functions are complete"))
    ```
    """
    async def run_chain() -> None:
        result = None
        for coro in methods:
            result = await coro
        return result
    
    return asyncio.create_task(run_chain())

class ExponentialBackoffException(Exception):
    ...

async def exponential_backoff[T](
    func: Callable[[], Awaitable[T]],
    *,
    attempts: int = 3,
    initial_delay: float = 0.1,
    max_delay: float = 10.0,
    backoff_factor: float = 2.0,
    exceptions: tuple[type[Exception], ...] = (Exception,)
) -> T:
    """
    Execute an async function with exponential backoff retry logic.

    Args:
        func: Async callable to execute (use lambda if args needed)
        attempts: Maximum number of attempts (must be >= 1)
        initial_delay: Initial delay in seconds before first retry
        max_delay: Maximum delay between retries (caps exponential growth)
        backoff_factor: Multiplier for delay after each failed attempt
        exceptions: Tuple of exception types to catch and retry on. Pass an 
                    empty tuple to raise on any exception.

    Usage:
    ```
    result = await exponential_backoff(lambda: my_func(some_var, 3))
    ```
    """
    if attempts < 1:
        raise ValueError("attempts must be >= 1")
    
    for attempt in range(attempts):
        try:
            return await func()
        except exceptions as ex:
            
            # Max attempts reached, last last exception
            if attempt == attempts - 1:
                raise ExponentialBackoffException(ex)
            
            # Calculate delay with exponential backoff
            delay = min(initial_delay * (backoff_factor ** attempt), max_delay)
            await asyncio.sleep(delay)
    
    # This should never be reached, but satisfies the type checker
    raise RuntimeError("Unreachable code somehow reached.")


# Decorator version of the above
def with_exponential_backoff[T](
    attempts: int = 3,
    initial_delay: float = 0.1,
    max_delay: float = 10.0,
    backoff_factor: float = 2.0,
    exceptions: tuple[type[Exception], ...] = (Exception,)
):
    """
    Decorator to add exponential backoff to an async function.
    
    Example:
        @with_exponential_backoff(attempts=5, initial_delay=0.2)
        async def flaky_database_call():
            return await db.query(...)
    """
    def decorator(func: Callable[..., Awaitable[T]]) -> Callable[..., Awaitable[T]]:
        async def wrapper(*args, **kwargs) -> T:
            return await exponential_backoff(
                lambda: func(*args, **kwargs),
                attempts=attempts,
                initial_delay=initial_delay,
                max_delay=max_delay,
                backoff_factor=backoff_factor,
                exceptions=exceptions
            )
        return wrapper
    return decorator


def debounce(delay_in_seconds: float):
    """
    Async debounce decorator.
    """
    def decorator(func):
        task = None
        
        @wraps(func)
        async def debounced(*args, **kwargs):
            nonlocal task
            
            # Cancel previous pending call
            if task is not None and not task.done():
                task.cancel()
            
            # Schedule new call
            async def delayed_call():
                await asyncio.sleep(delay_in_seconds)
                if asyncio.iscoroutinefunction(func):
                    await func(*args, **kwargs)
                else:
                    func(*args, **kwargs)
            
            task = asyncio.create_task(delayed_call())
        
        return debounced
    return decorator