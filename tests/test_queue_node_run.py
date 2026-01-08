from typing import Self
from attr import dataclass
from ailine.common.chaos import Chaos, ChaosCalculation, ChaosConfig

from ailine.common.database import DatabaseSerializableProtocol, SqliteRowDict
from ailine.common.services import Services
from ailine.common.utils import time_now_ms
from ailine.core.pipeline.models import Pipeline
from ailine.core.queue_node.master_node import MasterNode, MasterNodeSettings, MasterProcessLoopException
from ailine.core.pipeline.context import QueueNodeExecutionContext
from ailine.core.run.models import QueueNodeProcessState
from ailine.core.run.rules import pipeline_is_valid
from ailine.common.sql_import import SQL

from tests.silo.mock_pipelines import MockPipelineSilo
from tests.testing_utils import ask_launch_harlequin, copy_harlequin_to_clipboard

from .fixtures import startup, chaos_config # type: ignore


# AREAS OF IMPROVEMENT
# TODO: Need to test stopping and re-starting the entire queue, ensuring items half-way
#       through processing are picked back up etc.
# TODO: Once we implement rate limiting, would be good to track process time vs
#       intended (if rate limit was followed correctly) - could even fail if too 
#       fast/slow (this would require Chaos to be turned off!)

@dataclass
class PathwayResponse(DatabaseSerializableProtocol):
    eligible: int
    finished: int

    @classmethod
    def from_row(cls, sqlite_row: SqliteRowDict) -> Self:
        return cls(**sqlite_row)

async def test_single_simple_run(chaos_config: ChaosConfig):
    """Processes a single, simple (single-transform) Run"""
    Services.get(Chaos).set_config(chaos_config)
    pipelines = [MockPipelineSilo.simple_pipeline()]
    await kickoff_bg_process(pipelines)   

async def test_multiple_simple_runs(chaos_config: ChaosConfig):
    """Processes multiple simple (single-transform) pipelines running in parallel"""
    Services.get(Chaos).set_config(chaos_config)
    pipelines = [
        MockPipelineSilo.user_pipeline(), 
        MockPipelineSilo.product_pipeline(), 
        MockPipelineSilo.order_pipeline()]
    await kickoff_bg_process(pipelines)

async def test_parallel_pipeline_run(chaos_config: ChaosConfig):
    """Processes a single pipeline run featuring NO dependencies"""
    Services.get(Chaos).set_config(chaos_config)
    await kickoff_bg_process([MockPipelineSilo.parallel_pipeline()])

async def test_sequential_pipeline_run(chaos_config: ChaosConfig):
    """Processes a single, more complex pipeline with dependencies between steps"""
    Services.get(Chaos).set_config(chaos_config)
    await kickoff_bg_process([MockPipelineSilo.sequential_pipeline()])

async def execute_pipeline(pipeline: Pipeline) -> QueueNodeProcessState:
    success, errors = pipeline_is_valid(pipeline)
    assert success is True and errors is None
    
    exec_ctx = QueueNodeExecutionContext()
    res = await exec_ctx.execute_pipeline(pipeline)

    # await run_context.close()
    assert res is not None
    return res

async def kickoff_bg_process(pipelines: list[Pipeline]):

    copy_harlequin_to_clipboard()
    start_time = time_now_ms()

    GREEN = "\033[32m"
    RED = "\033[31m"
    WHITE = "\033[37m"
    RESET = "\033[0m"

    for pipe in pipelines:
        _ = await execute_pipeline(pipe)

    bp = MasterNode(MasterNodeSettings(True, "log"))
    try:
        await bp.main_loop()
    except MasterProcessLoopException:
        if Services.get(Chaos).factor == 1:
            print(f"{GREEN}EXPECTED FAILURE ENCOUNTERED{GREEN}")
            print(f"{GREEN}!! REMAIN CALM !!{GREEN}")
        else:
            print(f"{RED}!! UNEXPECTED FAILURE ENCOUNTERED IN PRIMARY LOOP !!{RED}")
            ask_launch_harlequin()
            raise
        
    except Exception:
        print(f"{RED}!! UNEXPECTED FAILURE ENCOUNTERED IN PRIMARY LOOP !!{RED}")
        ask_launch_harlequin()
        raise

    ctx = Services.get(QueueNodeExecutionContext)
    async with ctx:
        complete_runs = await ctx.db.query_single_scalar(int, "SELECT COUNT(*) FROM queue_node WHERE node_type = 'pipeline-node' AND state IN('finished', 'finished_with_errors')")
        failed_runs = await ctx.db.query_single_scalar(int, "SELECT COUNT(*) FROM queue_node WHERE node_type = 'pipeline-node' AND state IN('failure')")
        total_runs = await ctx.db.query_single_scalar(int, "SELECT COUNT(*) FROM queue_node WHERE node_type = 'pipeline-node'")

        complete_steps = await ctx.db.query_single_scalar(int, "SELECT COUNT(*) FROM queue_node WHERE node_type = 'step-node' AND state IN('finished', 'finished_with_errors')")
        failed_steps = await ctx.db.query_single_scalar(int, "SELECT COUNT(*) FROM queue_node WHERE node_type = 'step-node' AND state IN('failure')")
        total_steps = await ctx.db.query_single_scalar(int, "SELECT COUNT(*) FROM queue_node WHERE node_type = 'step-node'")
        
        complete_records = await ctx.db.query_single_scalar(int, "SELECT COUNT(*) FROM queue_node WHERE node_type = 'transform-node' AND state IN('finished')")
        failed_records = await ctx.db.query_single_scalar(int, "SELECT COUNT(*) FROM queue_node WHERE node_type = 'transform-node' AND state IN('failure')")
        total_records = await ctx.db.query_single_scalar(int, "SELECT COUNT(*) FROM queue_node WHERE node_type = 'transform-node'")

        res = await ctx.db.query_single(PathwayResponse, SQL.relative("db_scripts/successful_path_nodes.sql"))
        assert res is not None

    # Print of some basic stats so we can sanity check things.
    end_time = time_now_ms()
    print(f"{WHITE}Stats ({GREEN}Complete{WHITE}/{RED}Failed{WHITE}/{WHITE}Total{WHITE}):")
    print(f"Total Duration: {(end_time - start_time) / 1000}s")
    print(f"Complete Pipelines: {GREEN}{complete_runs}{WHITE}/{RED}{failed_runs}{WHITE}/{WHITE}{total_runs}{WHITE}")
    print(f"Complete Steps: {GREEN}{complete_steps}{WHITE}/{RED}{failed_steps}{WHITE}/{WHITE}{total_steps}{WHITE}")
    print(f"Complete Records: {GREEN}{complete_records}{WHITE}/{RED}{failed_records}{WHITE}/{WHITE}{total_records}{WHITE}")
    print(f"Eligible: {GREEN}{res.finished}{WHITE}/{RED}{res.eligible - res.finished}{WHITE}/{WHITE}{res.eligible}{WHITE}")
    
    print(f"{RESET}")
     
    assert total_records is not None
    assert complete_records is not None
    
    # Check to see if we are within expected ELIGIBLE bounds. If we are not, it is a 
    # POTENTIAL indication that (non-Chaos) exceptions are being thrown as part of the 
    # process. Refer to the sql responsible for this successful paths calculation for 
    # info.
    ebounds = ChaosCalculation.theoretical_queue_bounds(
        Services.get(Chaos), res.eligible, 5)
    
    success = res.finished >= ebounds.min and res.finished <= ebounds.max
    print(f"Expecting {ebounds.min} <= {res.finished} <= {ebounds.max}, expected: {ebounds.expected}")
    if success:
        print(f"\n{GREEN}RESULT IS WITHIN TOLERANCE{GREEN}\n")
    else:
        print(f"\n{RED}RESULT IS OUTSIDE TOLERANCE{RED}\n")

    ask_launch_harlequin()

    assert res.finished >= ebounds.min and res.finished <= ebounds.max

    
