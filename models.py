from typing import Literal
from pydantic import BaseModel, Field, ConfigDict

class QuoteRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    rental_id: str
    action: Literal['extension', 'cancellation']
    days: int = Field(default=0, ge=0, le=7, strict=True)

class Quote(BaseModel):
    quote_id: str
    rental_id: str
    action: Literal['extension', 'cancellation']
    days: int
    cost: int = Field(ge=0)
    new_return_date: str | None = None

class CommitResult(BaseModel):
    status: Literal['success']
    rental_id: str
    action: Literal['extension', 'cancellation']
    cost: int

class Rental(BaseModel):
    customer_id: str
    status: Literal['active', 'reserved', 'cancelled']
    daily_rate: int = Field(ge=0)
    return_date: str

class TransactionStatus(BaseModel):
    status: Literal['pending', 'success', 'expired']
    result: CommitResult | None = None
