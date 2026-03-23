## 1.1.0

### Security:
During deployment, a default admin user will be created based on environment variables (ADMIN_EMAIL, ADMIN_PASSWORD, ADMIN_NAME). New admin will be recreated if email variable changes.


### Catalogue Search:
The search now also includes the catalogues of the Moravian Library (Moravská zemská knihovna). Specifically, we use MZK01 and MZK03.


## 1.0.0 - 2026-20-03
The initial release of the AI-assisted cataloguing application.

The core of the application lies in the extraction of key bibliographic information from scans of book pages (e.g. colophon, title page). This information will then be enriched by performing a search in various databases and sources. The application will return the assembled information in a format that can be converted to a MARC21 record.

The app architecture consists of a task queue, API, relational database, and S3 storage.


### Hatchet task queue

Task queue has the following workflow:
- `DigitizationWorkflowDAG`: the main processing workflow, which performs the following steps:
    1. **image preprocessing**: enhance image features for improved information extraction, size measurement and page type classification
    2. **bibliographic information extraction & assignment**: uses vision Large Language Models (VLLMs) to extract bibliographic information, such as title, author and publisher, from the scans.
    3. **catalogue querying**: based on the extracted information in the previous steps, the workflow searches in various library catalogues (VIAF, ALEPH) for existing records and author information.
    4. **postprocessing**: assembles the information into a unified format.

### API

The application provides an interface through a FastAPI REST API.

### Database

PostgreSQL database stores the information about books, batches and users.

### S3 storage

Images are stored in the S3 storage seaweedFS cluster.
