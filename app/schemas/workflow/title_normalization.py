from pydantic import BaseModel


class TitleNormalizationLLM(BaseModel):
    normalized_title: str
    normalized_subtitle: str


class PublisherNormalizationLLM(BaseModel):
    normalized_publisher: str


class PlaceNormalizationLLM(BaseModel):
    normalized_place: str


class SeriesNormalizationLLM(BaseModel):
    normalized_series: str

class NamesNormalizationLLM(BaseModel):
    lemmatized_names: list[str]
