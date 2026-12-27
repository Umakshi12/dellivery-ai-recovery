from pydantic import BaseModel, Field

class ShipmentImportRow(BaseModel):
    tenant_external_id: str = Field(min_length=1, max_length=128)
    awb: str = Field(min_length=1, max_length=128)
    customer_name: str | None = Field(default=None, max_length=200)
    customer_phone: str | None = Field(default=None, max_length=40)
    pincode: str | None = Field(default=None, max_length=12)
    shipment_status: str | None = Field(default=None, max_length=64)

class IngestionResult(BaseModel):
    received: int
    accepted: int
    rejected: int
    duplicate: int
    batch_id: str
