from pydantic import BaseModel


class SimpleInput(BaseModel):
    message: str


class EmptyModel(BaseModel):
    pass


class ImageProcessingInput(BaseModel):
    filenames: list[str]
    bucket_name: str = "images"


class ImageProcessingOutput(BaseModel):
    processed_files: list[str]
    status: str
