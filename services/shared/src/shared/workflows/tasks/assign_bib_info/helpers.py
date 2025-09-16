# from typing import Optional
# from typing import List
# from datetime import datetime
# import re
# from zoneinfo import ZoneInfo
# from shared.models.authority import AuthorDataPipeline
# from shared.models.extraction import BibliographyRecord
# from shared.models.workflow import Step, Evidence, Stage


# def _normalize_author_for_search(author: Optional[str]) -> Optional[str]:
#     if not author:
#         return None
#     a = author.strip()
#     a = re.sub(r"\s+", " ", a)
#     parts = a.title().split()
#     if len(parts) >= 2:
#         a = f"{parts[-1]}, {' '.join(parts[:-1])}"
#     return a


# def build_initial_author_object(
#     bib: BibliographyRecord,
#     image_refs: List[str],
#     t0: Optional[datetime] = None,
#     t1: Optional[datetime] = None,
# ) -> AuthorDataPipeline:
#     now = datetime.now(tz=ZoneInfo("Europe/Prague"))
#     started = (t0 or now).isoformat()
#     finished = (t1 or now).isoformat()

#     step = Step(
#         id="step_extraction",
#         kind="extraction",
#         started_at=started,
#         finished_at=finished,
#         inputs={"images": image_refs},
#         outputs={"author_string": bib.author},
#         evidence=[
#             Evidence(
#                 label="Extrakce informací z fotografií", kind="page_image", ref=ref
#             )
#             for ref in image_refs
#         ],
#     )
#     return AuthorDataPipeline(
#         bibliography=bib,
#         stage=Stage.DRAFT,
#         provenance=[step],
#         search_keys={
#             "author_string": bib.author,
#             "author_normalized": _normalize_author_for_search(bib.author),
#             "title": bib.title,
#             "year": str(bib.year_of_publishing) if bib.year_of_publishing else None,
#             "language": bib.language,
#         },
#     )
