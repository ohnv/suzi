from ailine.core.pipeline.models import Pipeline
from tests.silo.mock_steps import MockStepSilo

class MockPipelineSilo:

    @staticmethod
    def simple_pipeline() -> Pipeline:
        """Returns a simple pipeline with 1 step"""
        return MockPipelineSilo.user_pipeline()
    
    @staticmethod
    def parallel_pipeline() -> Pipeline:
        """Returns a pipeline with multiple steps, but no dependencies."""
        pipeline = Pipeline(filename="Parallel Pipeline.json")        
        a = MockStepSilo.user_step()
        b = MockStepSilo.product_step()
        c = MockStepSilo.order_step()
        pipeline.steps = [a, b, c]
        return pipeline

    @staticmethod
    def sequential_pipeline() -> Pipeline:
        """Returns a pipeline with multiple steps featuring staggered dependencies"""
        pipeline = Pipeline(filename="Sequential Pipeline.json")        
        a = MockStepSilo.user_step()
        b = MockStepSilo.product_step()
        c = MockStepSilo.order_step()

        b.depends_on = [a.internal_id]
        c.depends_on = [b.internal_id]
        pipeline.steps = [a, b, c]
        return pipeline

    @staticmethod
    def user_pipeline() -> Pipeline:
        p = Pipeline(
            filename="User Pipeline.json",
            internal_id="1c1e831d-dc7b-47c8-bf18-8db4ecc6546c")
        p.steps = [MockStepSilo.user_step()]
        return p

    @staticmethod
    def product_pipeline() -> Pipeline:
        p = Pipeline(
            filename="Product Pipeline", 
            internal_id="ab4cd6cd-f026-4314-ad4b-8abfbd300232")
        p.steps = [MockStepSilo.product_step()]
        return p

    @staticmethod
    def order_pipeline() -> Pipeline:
        p = Pipeline(
            filename="Order Pipeline", 
            internal_id="897e184b-6651-4850-b278-07365ce8437b")
        p.steps = [MockStepSilo.order_step()]
        return p
    
    