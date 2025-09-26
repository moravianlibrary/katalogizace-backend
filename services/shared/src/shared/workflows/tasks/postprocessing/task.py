from hatchet_sdk import Context
from shared.models.pipelineModels import WorkflowContext
from typing import Dict, List, Optional


def select_best_candidates(workflow_ctx: WorkflowContext):
    for marc_code, marc_code_fields in workflow_ctx.fields.items():
        for field in marc_code_fields:
            field_max_score = 0
            top_candidate = None
            for candidate in field.candidates:
                if candidate.score > field_max_score:
                    field_max_score = candidate.score
                    top_candidate = candidate
            if top_candidate is not None:
                field.selected_candidate_id = top_candidate.id


def render_MARC(workflow_ctx: WorkflowContext) -> Dict[str, List[Dict]]:
    """
    Returns:
        Dict mapping MARC field codes to lists of field representations.
        Each field representation contains:
        - tag: MARC field code (e.g., "100", "245")
        - ind1: First indicator (or None)
        - ind2: Second indicator (or None)  
        - subfields: List of subfield dicts with 'code' and 'value'
    """
    marc_record = {}
    
    for marc_code, marc_fields in workflow_ctx.fields.items():
        rendered_fields = []
        
        for field in marc_fields:
            if field.selected_candidate_id is None:
                continue
                
            selected_candidate = None
            for candidate in field.candidates:
                if candidate.id == field.selected_candidate_id:
                    selected_candidate = candidate
                    break
                    
            if selected_candidate is None:
                continue
                
            marc_representation = selected_candidate.marc_representation
            
            rendered_field = {
                "tag": marc_code,
                "ind1": marc_representation.ind1,
                "ind2": marc_representation.ind2,
                "subfields": []
            }
            
            for subfield in marc_representation.subfields:
                rendered_field["subfields"].append({
                    "code": subfield.code,
                    "value": subfield.value
                })
                
            rendered_fields.append(rendered_field)
            
        if rendered_fields:
            marc_record[marc_code] = rendered_fields
    
    return marc_record


def register(workflow, services, parents=None):
    @workflow.task(parents=parents)
    def postprocessing(input, ctx: Context) -> WorkflowContext:
        if parents and len(parents) > 0:
            parent_task_output = ctx.task_output(parents[0])
        else:
            parent_task_output = input
            
        workflow_ctx: WorkflowContext = WorkflowContext.model_validate(
            parent_task_output
        )
        
        select_best_candidates(workflow_ctx)
        
        marc_record = render_MARC(workflow_ctx)
        
        with open("workflow_ctx_dump.json", "w") as f:
            f.write(workflow_ctx.model_dump_json(indent=2))
            
        with open("marc_record_output.json", "w") as f:
            import json
            json.dump(marc_record, f, indent=2, ensure_ascii=False)
            
        return workflow_ctx

    return postprocessing
