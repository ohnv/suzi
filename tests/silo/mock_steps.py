
from ailine.core.pipeline.models import ActionStep, BatchConfig
from tests.silo.mock_actions import MockActionSilo

class MockStepSilo:

    # TODO: Pull from some test config file.
    BATCH_COUNT_SIZE = 30

    @staticmethod
    def user_step() -> ActionStep:
        action = MockActionSilo.user_action()
        return ActionStep(
            title="user_transform.json",
            action=action,
            batch=BatchConfig(
                source_provider_id=action.preview_source.source_provider_id,
                source_id=action.preview_source.source_id,
                display_key="username",
                sort_key="user_id",
                end=MockStepSilo.BATCH_COUNT_SIZE
            )
        )

    @staticmethod
    def product_step() -> ActionStep:
        action=MockActionSilo.product_action()
        return ActionStep(
            title="product_transform.json",
            action=action,
            batch=BatchConfig(
                source_provider_id=action.preview_source.source_provider_id,
                source_id=action.preview_source.source_id,
                display_key="price",
                sort_key="product_id", 
                end=MockStepSilo.BATCH_COUNT_SIZE
            )
        )

    @staticmethod
    def order_step() -> ActionStep:
        action=MockActionSilo.order_action()
        return ActionStep(
            title="order_transform.json",
            action=action,
            batch=BatchConfig(
                source_provider_id=action.preview_source.source_provider_id,
                source_id=action.preview_source.source_id,
                display_key="email",
                sort_key="order_id",
                end=MockStepSilo.BATCH_COUNT_SIZE
            )
        )