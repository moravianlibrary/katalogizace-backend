import requests
import xml.etree.ElementTree as ET
from rich import print

url = "https://services.dnb.de/sru"


# Parameters for the search
query = "dc.title=Babicka obrazy venkovskeho zivota"
params = {
    "operation": "searchRetrieve",
    "version": "1.1",
    "query": query,
    "recordSchema": "MARC21-xml",
    "maximumRecords": 10,
}

response = requests.get(url, params=params)
# try:
response = requests.get(url, params=params)
response.raise_for_status()

# Parse the XML response
root = ET.fromstring(response.content)

# Define namespaces (SRU uses namespaces heavily)
ns = {
    "sru": "http://www.loc.gov/zing/srw/",
    "marc": "http://www.loc.gov/MARC21/slim",
}
num_records_elem = root.find(".//sru:numberOfRecords", ns)
print(f"[yellow] query: {query} [/yellow]")
print(int(num_records_elem.text) if num_records_elem is not None else 0)


# def get_page(page_number, page_size=10):
#     start_record = (page_number - 1) * page_size + 1

#     params = {
#         "operation": "searchRetrieve",
#         "version": "1.1",
#         "query": "dc.title=Babicka obrazy z vesnickeho zivota",
#         "recordSchema": "marcxml",
#         "startRecord": start_record,
#         "maximumRecords": page_size,
#     }

#     response = requests.get(url, params=params)
#     response = requests.get(url, params=params)
#     response.raise_for_status()

#     root = ET.fromstring(response.content)

#     ns = {
#         "sru": "http://www.loc.gov/zing/srw/",
#         "marc": "http://www.loc.gov/MARC21/slim",
#     }
#     records = root.findall(".//marc:record", ns)
#     [
#         convert_marcxml_to_existing_record_model(
#             record, source="Library of Congress (SRU)", namespaces=ns
#         )
#         for record in records
#     ]
#     return records


# get_page(1, page_size=15)

# num_records_elem = root.find(".//sru:numberOfRecords", ns)
#     # Find the MARC record data within the SRU response
#     records = root.findall(".//marc:record", ns)

#     if records:
#         for record in records:
#             existing_record = convert_marcxml_to_existing_record_model(
#                 record, source="Library of Congress (SRU)", namespaces=ns
#             )
#             print(existing_record)
#     else:
#         print("No records found.")

# except requests.exceptions.RequestException as e:
#     print(f"Error connecting to LoC: {e}")


# def fetch_all_sru_records(base_url, query, record_schema="marcxml", batch_size=10):
#     all_records = []
#     start_record = 1

#     while True:
#         params = {
#             "operation": "searchRetrieve",
#             "version": "1.1",
#             "query": query,
#             "recordSchema": record_schema,
#             "startRecord": start_record,
#             "maximumRecords": batch_size,
#         }

#         response = requests.get(base_url, params=params)
#         root = ET.fromstring(response.content)

#         ns = {
#             "sru": "http://www.loc.gov/zing/srw/",
#             "marc": "http://www.loc.gov/MARC21/slim",
#         }

#         num_records_elem = root.find(".//sru:numberOfRecords", ns)
#         total_records = (
#             int(num_records_elem.text) if num_records_elem is not None else 0
#         )

#         records = root.findall(".//marc:record", ns)
#         all_records.extend(records)

#         if start_record + len(records) - 1 >= total_records or len(records) == 0:
#             break

#         start_record += batch_size

#     return all_records
