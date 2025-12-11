from pydantic_settings import BaseSettings


# The field can be changed with environment variables, e.g., LIBRARY_SIGLA, LIBRARY_NAME, LIBRARY_MARC_AGENCY
class LibraryConfig(BaseSettings):
    sigla: str = "BOA001"
    name: str = "Moravská zemská knihovna"
    MARC_agency: str = "CZ"
    MARC_organization_code: str = "CZ-BrMZK"

    class Config:
        env_prefix = "LIBRARY_"
