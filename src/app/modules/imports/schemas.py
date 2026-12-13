import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ImportJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    total: int
    processed: int
    created_count: int
    error_count: int
    file_path: str
    error_report_path: str | None
    created_at: datetime
    updated_at: datetime


class ImportErrorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_id: uuid.UUID
    row_number: int
    field: str
    message: str
