from hatchet_sdk import Context
from shared.utils import encode_image, try_and_parse_response
from datetime import timedelta
from rich import print
from shared.models.assign_bib_info import AssignBibInfoOutput, BibliographyRecord
from .prompt import prompt
from shared.models.pipelineModels import (
    WorkflowContext,
    Field,
    MARCFieldCandidate,
    Stage,
    MarcFieldValue,
    Step,
    StepKind,
    Evidence,
    EvidenceKind,
    MarcSubfield,
)
from shared.workflows.helpers import NameConverter


def register(workflow, services, parents=None):
    @workflow.task(parents=parents, execution_timeout=timedelta(minutes=2))
    def assign_bib_info(input, ctx: Context) -> WorkflowContext:
        ocr_task_output = ctx.task_output(parents[0])
        workflow_ctx: WorkflowContext = WorkflowContext.model_validate(ocr_task_output)
        processed_image_names = services.storage.list_book_images(
            "images", input.storage_book_uuid, "processed"
        )
        images = [
            services.storage.download_image("images", key)
            for key in processed_image_names
        ]

        base64_images = [encode_image(image) for image in images]

        completion = services.llm.chat.completions.create(
            model="qwen/qwen2.5-vl-7b",
            messages=[
                {
                    "role": "user",
                    "content": [{"type": "text", "text": prompt}]
                    + [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{base64_img}"
                            },
                        }
                        for base64_img in base64_images
                    ],
                },
            ],
            temperature=0.1,
        )
        try:
            response = try_and_parse_response(completion.choices[0].message.content)
        except ValueError as e:
            print(e)
            return AssignBibInfoOutput(status=f"failed, {e}")

        bib = BibliographyRecord(**response)
        step = Step(
            kind=StepKind.EXTRACTION,
            agent="qwen-ocr-bib-info",
            inputs={"images": processed_image_names},
            evidence=[
                Evidence(label="OCR Text + Page Images", kind=EvidenceKind.PAGE_IMAGE)
            ],
            outputs={"author": bib.author},
        )
        author_field = Field(
            marc_code="100",
            repeatable=False,
            stage=Stage.DRAFT,
            candidates=[
                MARCFieldCandidate(
                    provenance=[step],
                    score=0.75,
                    marc_representation=MarcFieldValue(
                        ind1=None,
                        ind2=None,
                        subfields=[
                            MarcSubfield(
                                code="a",
                                value=NameConverter.to_authorized_form(bib.author),
                            ),
                        ],
                    ),
                )
            ],
        )
        workflow_ctx.raw_extracted_bibliography = bib
        workflow_ctx.fields = dict()
        workflow_ctx.fields[author_field.marc_code] = author_field

        return workflow_ctx

    return assign_bib_info
