from collections import deque
from typing import Literal

import pytest
from ailine.common.chaos import Chaos, ChaosCalculation, ChaosConfig, ChaosException

from .fixtures import chaos_config # type: ignore

class RetryItem:
    retry_count: int
    state: Literal["pass", "fail"]

    def __init__(self):
        self.retry_count = 0
        self.state = "pass"


@pytest.fixture(params=[1, 2, 5])
def chaos_throws(request) -> int:   # type: ignore
    """The Chaos Config controls the level of 'chaos' introduced within certain tests."""
    return request.param            # type: ignore

@pytest.fixture(params=[0, 2, 5])
def retry_count(request) -> int:    # type: ignore
    return request.param            # type: ignore

def test_theoretical_bounds_calculation(chaos_config: ChaosConfig, retry_count: int, chaos_throws: int):
    chaos = Chaos()
    chaos.set_config(chaos_config)

    ITEM_COUNT = 100
    MAX_RETRIES = retry_count

    items = deque([RetryItem() for _ in range(ITEM_COUNT)])
    passed: int = 0
    failed: int = 0

    # Loop over every item in the list, causing chaos the specified number of times,
    # retrying the specified maximum times.
    while items: 
        item = items.popleft() 
        
        try:
            for i in range(chaos_throws):
                chaos.maybe(callsite_prefix=str(i))

            passed += 1
        except ChaosException:
            if item.retry_count >= MAX_RETRIES:
                failed += 1
            else:
                # Increase retry count and add item back to (de)queue
                item.retry_count += 1
                items.append(item)

    # Determine theoretical min/max/expected completion rate
    bounds = ChaosCalculation.theoretical_queue_bounds(
        chaos, ITEM_COUNT, MAX_RETRIES)
    
    print("\n")
    print("passed: ", passed)
    print("failed: ", failed)
    print("bounds: ", bounds.min, bounds.max, bounds.expected)

    assert passed >= bounds.min and passed <= bounds.max

