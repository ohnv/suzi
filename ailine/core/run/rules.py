from ailine.core.pipeline.models import ActionStep, Pipeline

# TODO: We should check to ensure all plugins required for the pipeline to run are
# present. If not, don't process this particular run until all required plugins are
# available.
def pipeline_is_valid(pipeline: Pipeline) -> tuple[bool, list[str] | None]:
    """
    Verifies that the run is suitable for processing.
    """
    errors: list[str] = []

    if len(pipeline.steps) == 0:
        errors.append(f"No steps found")

    def verify_step(step: ActionStep): 
    
        if step.action is None:
            errors.append(f"Step [{step.title}] missing required 'action'!")
            return

        if not step.action.transform_provider_id:
            errors.append(f"Step [{step.title}] missing transform_provider_id")

        if not step.action.transform_model_id:
            errors.append(f"Step [{step.title}] missing transform_model_id")

        if not step.action.instruction_template:
            errors.append(f"Step [{step.title}] missing instructions")
    
        if not step.batch.source_provider_id:
            errors.append(f"Step [{step.title}] missing source_provider_id")

        if not step.batch.source_id:
            errors.append(f"Step [{step.title}] missing source_id")

        if not step.batch.display_key:
            errors.append(f"Step [{step.title}] missing display key")

        if not step.batch.sort_key:
            errors.append(f"Step [{step.title}] missing batch sort key")

    for step in pipeline.steps:
        verify_step(step)

    if len(errors) > 0:
        print("Not valid: ", errors)

    return (True, None) if len(errors) == 0 else (False, errors)
