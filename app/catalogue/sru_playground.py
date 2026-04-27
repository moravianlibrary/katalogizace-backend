from app.catalogue.query_SRU import search_for_existing_records_all_SRU
from rich import print

rec = search_for_existing_records_all_SRU(
    title="Ostrava",
    source="British Library Integrated Catalogue",
    base_url="https://mit.alma.exlibrisgroup.com/view/sru/01MIT_INST",
    version="1.2",
    record_schema="marcxml",
    title_index="alma.title",
    creator_index="alma.creator",
    date_index="alma.main_pub_date",
    records_limit=10,
)



# rec = search_for_existing_records_all_SRU(title="Ostrava", base_url="http://bvbr.bib-bvb.de:5661/bvb01sru")

print(rec)
