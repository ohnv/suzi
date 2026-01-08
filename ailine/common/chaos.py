from dataclasses import dataclass
import inspect
import math
import random
from textwrap import dedent
from typing import override

@dataclass
class ChaosException(Exception):
    message: str
    data: object | None

    file: str
    line: int
    function: str

    @override
    def __str__(self) -> str:
        return dedent(f"""
            Chaos struck!
            Message: {self.message}

            File: {self.file}
            Line: {self.line}
            Function: {self.function}
        """)


@dataclass
class ChaosConfig:
    enabled: bool = False
    probability: float = 0.1


class Chaos:
    """
    Used to randomly raise exceptions within code. Useful for testing purposes.
    Not designed to be enabled in production code.

    ## Best Practices
    - Chaos is best used in looping or recursive systems where you wish to test
      the resilience of the entire system under failure conditions. Do retries
      work, do sibling processes continue to run or does the entire thing crash,
      etc.
    - Place calls to chaos.maybe() thoughtfully - ideally in areas there is an
      actual chance of an exception occurring. Throwing an exception in code
      that in reality will NEVER throw is a waste of time

    ## Testing - What 'passes'?
    When writing tests designed to use Chaos, it can be difficult to determine
    what constitutes success and what does not. For instance if you are
    processing a queue with 10,000 items and a chaos probability of 10%, but
    there are 3 .maybe() calls within your loop, and items can retry 5 times
    before they fail, etc... what is a realistic min/max completion % to aim
    for? Luckily, you can use the provided ChaosCalculation class to help with
    this situation.
    """
    _default_probability: float
    _enabled: bool

    _total_calls: int
    _exceptions_raised: int

    _callsites: set[str]
    """Tracks unique callsites. Used to determine theoretical success rate."""

    @property
    def exceptions_raised(self) -> int:
        return self._exceptions_raised

    @property
    def total_calls(self) -> int:
        return self._total_calls

    @property
    def total_callsites(self) -> int:
        return len(self._callsites)

    @property
    def factor(self) -> float:
        """
        Probability of any 1 call to Chaos.maybe() raising an exception.
        Range: 0.0 - 1.0
        """
        return self._default_probability

    def __init__(self):
        self._default_probability = 0.1
        self._enabled = False
        self._exceptions_raised = 0
        self._total_calls = 0
        self._callsites = set()

    def set_config(self, config: ChaosConfig):
        assert config.probability >= 0 and config.probability <= 1
        self._default_probability = config.probability
        self._enabled = config.enabled

    def maybe(self,
              probability: float | None = None,
              callsite_prefix: str = "",
              exception: Exception | None = None):

        if not self._enabled:
            return

        # Get stack information
        stack = inspect.stack()
        caller = stack[1]  # 0 is current frame, 1 is caller

        # Track unique callsites
        callsite = f"{callsite_prefix}{caller.filename}-{caller.function}-{caller.lineno}"
        self._callsites.add(callsite)

        self._total_calls += 1

        chance = probability or self._default_probability
        if random.random() < chance:
            self._exceptions_raised += 1

            if exception is None:
                raise ChaosException(
                    message="Random Chaos",
                    data=None,
                    file=caller.filename,
                    line=caller.lineno,
                    function=caller.function,
                    #  code_context=caller.code_context[0].strip() if caller.code_context else 'N/A'
                )
            else:
                exception.add_note(caller.filename)
                exception.add_note(str(caller.lineno))
                exception.add_note(caller.function)
                raise exception


class TheoreticalBounds:
    """Theoretical min/max bounds of processed nodes when using Chaos testing."""
    min: int
    max: int
    expected: int

    def __init__(self, min: int, max: int, expected: int):
        self.min = min
        self.max = max
        self.expected = expected


class ChaosCalculation:
    """
    Provides some functions to help calculate completion rates for test code which
    utilizes the Chaos class for resilience testing.
    """

    @classmethod
    def theoretical_queue_bounds(
        cls, chaos: Chaos, total_nodes: int, max_retries: int) -> TheoreticalBounds:
        """
        Calculates the theoretical bounds of the 'pass' rate for a given processing
        queue.

        WARNING: Limited scope - assumes Chaos class has only been used within
        your test's scope. If you need to test multiple chaos pathways at once, you can
        register multiple named singleton Chaos instances with the 'Services' class.
        """

        if chaos.factor == 0:
            return TheoreticalBounds(total_nodes, total_nodes, total_nodes)

        if chaos.factor == 1.0:
            return TheoreticalBounds(0, 0, 0)

        # Calculate likelihood of a single attempt succeeding
        attempt_success_percent = (1 - chaos.factor) ** chaos.total_callsites

        # Calculate likelihood of eventual success
        # Example: 1 - (0.3^3) = 1 - 0.027 = 0.973 = 97.3%
        attempt_fail_percent = 1 - attempt_success_percent
        total_attempts = 1 + max_retries
        eventual_success_percent = 1 - ((attempt_fail_percent) ** (total_attempts))

        # Calculate expected success total
        expected_success_count = total_nodes * eventual_success_percent

        # Calculate expected variance
        variance = total_nodes * eventual_success_percent * (1 - eventual_success_percent)
        std_dev = math.sqrt(variance) # bring back to units in line with node count.

        # Allow a small amount of deviation. 3 standard deviations means ~99% of test
        # runs should pass. Lowering this value will make the tests more "strict" but
        # will also lead to more "false negatives"
        allowed_deviation = 3 * std_dev

        return TheoreticalBounds(
            max(0, int(expected_success_count - allowed_deviation)),
            min(total_nodes, int(expected_success_count + allowed_deviation) + 1),
            int(expected_success_count)
        )
