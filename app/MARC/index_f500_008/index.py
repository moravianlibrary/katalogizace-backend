from app.domain.enums import ImageCategory
from app.schemas.workflow.provenance import Stage
from app.schemas.MARC.fields import MARCDataField, MARCFieldCandidate, MARCFieldValue, MARCSubfield



def assign_f500_index() -> MARCDataField:
    return MARCDataField(
        repeatable=True,
        MARC_code="500",
        stage=Stage.DRAFT,
        candidates=[
            MARCFieldCandidate(
                provenance=[],
                is_extracted=True,
                score=0.75,
                MARC_representation=MARCFieldValue(
                    subfields=[
                        MARCSubfield(code="a", value="Obsahuje rejstřík")
                    ]
                )
            )
        ]
    )


def has_index(page_types: list[ImageCategory]):
    return ImageCategory.INDEX in page_types




