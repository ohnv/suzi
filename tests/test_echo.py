import logging
from typing import Any, cast

import pytest
import textual

from ailine.common.echo import Echo, create_echo
from tests.silo.mock_steps import MockStepSilo


echo_variants: list[Echo] = [
    create_echo("print", None),
    create_echo("logger", logging.getLogger()),
    create_echo("textual", textual.log)
]
@pytest.fixture(params=echo_variants, ids=["print", "logger", "textual"])
def echo_fxt(request: Any) -> Echo:
    return cast(Echo, request.param)

def test_call_all_echo_levels_basic(echo_fxt: Echo) -> None:
    echo = echo_fxt
    echo.info("BASIC")
    echo.debug("DEBUG")
    echo.warning("WARNING")
    echo.error("ERROR")

def test_call_all_echo_levels_composite(echo_fxt: Echo) -> None:
    echo = echo_fxt
    echo.info(MockStepSilo.order_step())
    echo.debug(MockStepSilo.order_step())
    echo.warning(MockStepSilo.order_step())
    echo.error(MockStepSilo.order_step())

def test_call_all_echo_levels_combined(echo_fxt: Echo) -> None:
    echo = echo_fxt
    echo.info("BASIC", MockStepSilo.order_step())
    echo.debug("DEBUG", MockStepSilo.order_step())
    echo.warning("WARNING", MockStepSilo.order_step())
    echo.error("ERROR", MockStepSilo.order_step())