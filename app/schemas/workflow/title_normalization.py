from pydantic import BaseModel


class TitleNormalizationLLM(BaseModel):
    normalized_title: str
    normalized_subtitle: str
