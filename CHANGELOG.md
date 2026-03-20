## 1.0.0 - 2026-20-03
The initial release for the AI-assisted cataloging application.

The core of the application lies in extraction of key bibliographic information from scans of book pages (e.g. colophon, title page). This information will then be enriched by performing search in various databases and sources. The application will return the assembled information in a format that can be converted to MARC21 record.

The app architecture consists of task queue, API, relational database, and an S3 storage.


### Hatchet task queue

Task queue has the following workflow:
- `DigitizationWorkflowDAG`: the main processing workflow which performs the following steps:
    1. **image preprocessing**: enhance image features for improved information extraction, size measurement and page type classification
    2. **bibliographic information extraction & assignment**: uses vision Large Language Models (VLLMs) to extract bibliographic information, such as title, author and publisher, from the scans.
    3. **catalogue querying**: based on the extracted information in the previous steps, the workflow searches in various library catalogues (VIAF, ALEPH) for existing records and author information.
    4. **postprocessing**: assembles the information into a unified format.

### API

The application provides interface through fastAPI RestAPI

### Database

PostgreSQL database stores the information about books, batches and users.

### S3 storage

Images are stored in S3 storage seaweedFS cluster.
