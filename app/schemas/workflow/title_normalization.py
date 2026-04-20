from pydantic import BaseModel


class TitleNormalization(BaseModel):
    title: str
    subtitle: str | None
    original_title: str | None
    original_subtitle: str | None


class PublisherNormalization(BaseModel):
    normalized_publisher: str


class PlaceNormalization(BaseModel):
    normalized_place: str


class SeriesNormalization(BaseModel):
    normalized_series: str

class NamesNormalization(BaseModel):
    lemmatized_names: list[str]
