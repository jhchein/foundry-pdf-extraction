"""Pydantic models for extraction output and built-in example schemas.

This module defines:
- ``ExtractionResult`` — the envelope every extraction call returns.
- ``Usage`` — token-usage counters echoed back to the caller.
- ``CustomsDocumentSchema`` — a **generic** example schema that ships with the
  demo.  Callers can supply any ``BaseModel`` subclass instead.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


# ── Result envelope ─────────────────────────────────────────────────────────


class Usage(BaseModel):
    """Token usage reported by the model."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class ExtractionResult(BaseModel):
    """Standardised return type for both extraction paths."""

    status: Literal["success", "error"]
    data: dict = Field(default_factory=dict)
    model: str = ""
    usage: Usage = Field(default_factory=Usage)
    error: str | None = None


# ── Built-in example schema ────────────────────────────────────────────────


class LineItem(BaseModel):
    """A single line item on a customs / trade document."""

    item_number: str | None = Field(None, description="Item or position number")
    description: str | None = Field(None, description="Goods / commodity description")
    quantity: str | None = Field(None, description="Quantity with unit (e.g. '150 KG')")
    value: str | None = Field(
        None, description="Declared value with currency (e.g. 'EUR 1 234.56')"
    )
    tariff_code: str | None = Field(None, description="HS / tariff classification code")
    origin_country: str | None = Field(
        None, description="Country of origin (ISO code or name)"
    )


class CustomsDocumentSchema(BaseModel):
    """Generic extraction target for a customs / trade document.

    Field names are intentionally generic — swap this model for a
    customer-specific one at call time.
    """

    document_type: str | None = Field(
        None,
        description="Type of document (e.g. 'Invoice', 'Customs Declaration')",
    )
    document_number: str | None = Field(
        None, description="Primary document / reference number"
    )
    document_date: str | None = Field(
        None, description="Issue date of the document (ISO 8601 preferred)"
    )
    sender_name: str | None = Field(None, description="Name of the sender / exporter")
    sender_address: str | None = Field(
        None, description="Address of the sender / exporter"
    )
    receiver_name: str | None = Field(
        None, description="Name of the receiver / importer"
    )
    receiver_address: str | None = Field(
        None, description="Address of the receiver / importer"
    )
    total_value: str | None = Field(
        None, description="Total declared value with currency"
    )
    currency: str | None = Field(None, description="Currency code (e.g. 'EUR', 'USD')")
    incoterm: str | None = Field(None, description="Incoterm (e.g. 'DAP', 'CIF')")
    transport_mode: str | None = Field(
        None, description="Mode of transport (e.g. 'Sea', 'Air', 'Road')"
    )
    line_items: list[LineItem] = Field(
        default_factory=list,
        description="Individual line items / positions in the document",
    )
