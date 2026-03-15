"""Pydantic schemas for the PDF extractor agent."""

from pydantic import BaseModel, Field
from typing import Optional


class PostalRecord(BaseModel):
    """A single deposit account record extracted from the PDF.
    
    Maps to one row in the 'Deposit Accounts List' table.
    """
    sr_no: int = Field(..., description="Serial number")
    account_no: str = Field(..., description="12-digit account number")
    account_name: str = Field(..., description="Full account holder name (merged if multi-line)")
    amount_inr: float = Field(..., description="Denomination amount in INR (cleaned)")
    months_paid_upto: int = Field(..., description="Number of months/installments paid")
    installment_due_date: Optional[str] = Field(
        None,
        description="Next RD installment due date in DD-Mon-YYYY format, or null"
    )


class ExtractionResult(BaseModel):
    """Complete extraction result with all records and metadata."""
    total_records: int = Field(..., description="Total number of records extracted")
    records: list[PostalRecord] = Field(default_factory=list, description="Extracted records")
    processing_time_ms: float = Field(0, description="Time taken to process in milliseconds")
    issues: list[str] = Field(default_factory=list, description="Any issues encountered")
    source_file: str = Field("", description="Original PDF filename")
