from ailine.core.action.models import SourceConfig, TransformAction

class MockActionSilo:

    @staticmethod
    def user_action() -> TransformAction:
        return TransformAction(
            internal_id="3a683b16-8834-4fdf-8f64-404e553080d7",
            transform_provider_id="mock-transform-provider",
            transform_model_id="mock-transform-a",
            field_to_modify="email",
            instruction_template="This users email was entered into the system wrong. It needs to be their name ({{username}} followed by their age ({{age}}).\n\nE.g. \nName - Markus Wergweg\nAge - 44\nEmail -> markus.wergweg44@example.com.\nReturn the generated email only. Nothing else.",
            process_mode="overwrite",
            filename="mock-user-action.json",
            preview_source=SourceConfig(
                source_provider_id="mock-generated-datasource-provider",
                source_id="users",
            )
        )

    @staticmethod
    def product_action() -> TransformAction:
        return TransformAction(
            internal_id="e59c10ad-c055-4e69-a2af-f715b35a7053",
            transform_provider_id="mock-transform-provider",
            transform_model_id="mock-transform-a",
            field_to_modify="description",
            instruction_template="Generate a product description on the following:\nTitle: {{title}}\nPrice:{{price}}",
            process_mode="overwrite",
            filename="mock-product-action.json",
            preview_source=SourceConfig(
                source_provider_id="mock-generated-datasource-provider",
                source_id="products",
            )
        )

    @staticmethod
    def order_action() -> TransformAction:
        return TransformAction(
            internal_id="62826220-edda-479f-9a21-3d5076dca236",
            transform_provider_id="mock-transform-provider",
            transform_model_id="mock-transform-a",
            field_to_modify="customer_id",
            instruction_template="Generate a quirky but safe customer id based on their email address ({{email}}) and their order amount ({{amount}}). Return nothing but the generated username.",
            process_mode="overwrite",
            filename="mock-order-action.json",
            preview_source=SourceConfig(
                source_provider_id="mock-generated-datasource-provider",
                source_id="orders",
            )
        )
