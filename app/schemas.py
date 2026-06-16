from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models import BookingStatus


class BookingCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    booking_datetime: datetime = Field(alias="datetime")
    service_type: str = Field(min_length=1, max_length=100)

    model_config = ConfigDict(populate_by_name=True, str_strip_whitespace=True)


class BookingRead(BaseModel):
    id: int
    name: str
    booking_datetime: datetime = Field(alias="datetime")
    service_type: str
    status: BookingStatus
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class BookingStatusRead(BaseModel):
    id: int
    status: BookingStatus

    model_config = ConfigDict(from_attributes=True)


class BookingList(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[BookingRead]
