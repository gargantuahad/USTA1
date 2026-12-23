from pydantic import BaseModel, ConfigDict


class MediaFileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    url: str
    width: int
    height: int
