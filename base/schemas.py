from typing import Literal
from pydantic import BaseModel, Field, ConfigDict, field_validator

Intent = Literal['sku', 'knowledge', 'sku_and_knowledge', 'other']
class Slots(BaseModel):
    model_config = ConfigDict(extra='forbid')
    product_code: str | None = Field(None, pattern=r'^[A-Z0-9_-]{2,32}$')
    size: str | None = Field(None, max_length=16)
    color: str | None = Field(None, max_length=30)

class Route(BaseModel):
    model_config = ConfigDict(extra='forbid')
    intent: Intent
    slots: Slots = Field(default_factory=Slots)
    fields: list[Literal['material', 'length_cm', 'chest_cm', 'color', 'size']] = Field(default_factory=list)
    product_required: bool = False

class QueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    session_id: str = Field(min_length=8, max_length=100)
    query_id: str | None = Field(None, pattern=r'^[a-f0-9]{32}$')
    brand: str = Field(default='DEMO', pattern=r'^[A-Za-z0-9_-]{1,32}$')
    channel: str = Field(default='official', pattern=r'^[A-Za-z0-9_-]{1,32}$')
    slots: Slots = Field(default_factory=Slots)

    @field_validator('query')
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError('问题不能为空')
        return value.strip()

class Citation(BaseModel):
    source: str
    doc_id: str
    version: str
    parent_id: str | None = None
    chunk_ids: list[str] = Field(default_factory=list)
    text: str

class QueryResponse(BaseModel):
    status: Literal['answered', 'waiting_for_input', 'out_of_scope', 'evidence_insufficient', 'expired']
    answer: str
    route: str
    session_id: str
    query_id: str | None = None
    missing_fields: list[str] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    data: list[dict] = Field(default_factory=list)
    trace: dict = Field(default_factory=dict)
    elapsed_ms: float = 0
    mode: str
