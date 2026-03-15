"""PDF table parser — rule-based extraction using pdfplumber.

Handles:
- Multi-page table extraction
- Multi-line name merging
- Amount cleaning (strip Cr., Dr., commas)
- Date parsing (DD-Mon-YYYY)
"""

import re
import logging
from pathlib import Path
from typing import Optional

import pdfplumber

from .schemas import PostalRecord

logger = logging.getLogger(__name__)

# Expected column headers (flexible matching)
EXPECTED_HEADERS = [
    "select", "account no", "account name", "denomination",
    "month paid upto", "next rd installment due date"
]


def extract_records(pdf_path: str | Path) -> tuple[list[PostalRecord], list[str]]:
    """Extract all deposit account records from a PDF file.
    
    Args:
        pdf_path: Path to the PDF file.
        
    Returns:
        Tuple of (list of PostalRecord, list of issue strings).
    """
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    raw_rows = _extract_raw_tables(pdf_path)
    merged_rows = _merge_multiline_names(raw_rows)
    records, issues = _parse_rows(merged_rows)
    
    return records, issues


def _extract_raw_tables(pdf_path: Path) -> list[list[str]]:
    """Extract raw table rows from all pages of the PDF.
    
    Returns a list of rows, where each row is a list of cell strings.
    """
    all_rows = []
    
    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages, 1):
            tables = page.extract_tables()
            
            if not tables:
                logger.warning(f"No tables found on page {page_num}")
                continue
            
            for table in tables:
                for row in table:
                    # Skip None rows and header rows
                    if row is None:
                        continue
                    
                    # Clean each cell
                    cleaned = [_clean_cell(cell) for cell in row]
                    
                    # Skip header rows and empty rows
                    if _is_header_row(cleaned) or _is_empty_row(cleaned):
                        continue
                    
                    # Skip rows that are just page metadata
                    if _is_metadata_row(cleaned):
                        continue
                    
                    # Check for corrupted rows where all data is squashed into the first cell
                    unpacked = _try_unpack_compressed_row(cleaned)
                    if unpacked:
                        logger.info(f"Unpacked squashed row: {unpacked[0]} {unpacked[1]}")
                        all_rows.append(unpacked)
                        continue
                    
                    all_rows.append(cleaned)
    
    logger.info(f"Extracted {len(all_rows)} raw rows from {pdf_path.name}")
    return all_rows


def _try_unpack_compressed_row(row: list[str]) -> Optional[list[str]]:
    """Try to unpack a row where pdfplumber compressed all data into cell 0.
    
    Fixes edge cases like SR NO 97 where the string is:
    'GEETANJALI ANIL 97 020130051219 4,000.00 Cr. 18 27-Mar-2026 DESHPANDE'
    """
    if not row or not row[0]:
        return None
        
    text = str(row[0]).strip()
    
    # If other cells are mostly populated, it's not a compressed row
    other_populated = sum(1 for cell in row[1:] if cell and str(cell).strip())
    if other_populated > 1:
        return None
        
    # Pattern: NamePart1 SR_NO ACC_NO AMOUNT MONTHS DATE NamePart2
    pattern = r'^(.*?)\s*(\d+)\s+(\d{10,12})\s+([\d,]+\.?\d*\s*[CcDd]r\.)\s+(\d+)\s+(\d{1,2}-[a-zA-Z]{3}-\d{4})\s*(.*)$'
    match = re.match(pattern, text)
    
    if match:
        name1, sr_no, acc_no, amount, months, date_str, name2 = match.groups()
        full_name = f"{name1.strip()} {name2.strip()}".strip()
        # Return array in standard column layout expected by parser
        return [sr_no, acc_no, full_name, amount, months, date_str]
        
    return None


def _merge_multiline_names(rows: list[list[str]]) -> list[list[str]]:
    """Merge rows where the name spans multiple lines.
    
    Logic: If a row has no serial number, it's a continuation of the
    previous row's account_name field — UNLESS it contains footer keywords.
    """
    if not rows:
        return []
    
    merged = []
    
    for row in rows:
        sr_no_str = row[0] if row else ""
        
        # Check if this row has a valid serial number
        if sr_no_str and _is_integer(sr_no_str):
            # This is a new record
            merged.append(row[:])
        elif merged:
            # This is a continuation — but check if it's footer content first
            row_text = " ".join(cell for cell in row if cell).lower()
            if _is_footer_content(row_text):
                logger.info(f"Skipping footer content: {row_text[:60]}...")
                continue
            
            # Safe to merge — extract the name part
            continuation_name = ""
            for cell in row:
                if cell and not _is_amount(cell) and not _is_date(cell) and not _is_integer(cell):
                    continuation_name = cell.strip()
                    break
            
            if continuation_name and len(merged[-1]) > 2:
                # Double-check the continuation text itself isn't footer
                if _is_footer_content(continuation_name.lower()):
                    logger.info(f"Skipping footer in name: {continuation_name[:60]}...")
                    continue
                prev_name = merged[-1][2] or ""
                merged[-1][2] = f"{prev_name} {continuation_name}".strip()
        else:
            # Orphan continuation row before any main row — skip
            logger.warning(f"Skipping orphan continuation row: {row}")
    
    logger.info(f"Merged multiline names: {len(rows)} raw → {len(merged)} merged rows")
    return merged


# Footer keywords used to detect non-data content
_FOOTER_KEYWORDS = [
    "additional information",
    "the bank can use",
    "generic content",
    "function-specific",
    "customer-specific",
    "service level agreement",
    "terms & conditions",
    "terms and conditions",
    "remittance requests",
    "internet banking",
    "placeholder for displaying",
    "please submit all",
    "before 8 pm",
    "you have logged into",
    "govt. of india", "govt of india",
    "department of posts",
    "ministry of communication",
    "dop.mig", "dop:mig",
]


def _is_footer_content(text: str) -> bool:
    """Check if text contains footer/disclaimer keywords."""
    return any(kw in text for kw in _FOOTER_KEYWORDS)


def _strip_footer_from_text(text: str) -> str:
    """Remove footer content that may be embedded in a cell's text.
    
    Example: 'JAYRAM G GUNGEWAD Additional Information - Customer-specific...'
           → 'JAYRAM G GUNGEWAD'
    """
    text_lower = text.lower()
    earliest_pos = len(text)
    
    for kw in _FOOTER_KEYWORDS:
        pos = text_lower.find(kw)
        if pos != -1 and pos < earliest_pos:
            earliest_pos = pos
    
    if earliest_pos < len(text):
        cleaned = text[:earliest_pos].strip()
        # Remove trailing punctuation/separators
        cleaned = cleaned.rstrip('- ·•–—|')
        return cleaned.strip()
    
    return text


def _parse_rows(rows: list[list[str]]) -> tuple[list[PostalRecord], list[str]]:
    """Parse merged rows into PostalRecord objects.
    
    Returns:
        Tuple of (valid records, issue descriptions).
    """
    records = []
    issues = []
    
    for i, row in enumerate(rows):
        try:
            record = _parse_single_row(row, i + 1)
            if record:
                records.append(record)
        except Exception as e:
            issues.append(f"Row {i + 1}: {str(e)} — raw data: {row}")
            logger.warning(f"Failed to parse row {i + 1}: {e}")
    
    return records, issues


def _parse_single_row(row: list[str], row_num: int) -> Optional[PostalRecord]:
    """Parse a single row into a PostalRecord.
    
    Expected column order (after header mapping):
    [0] Select/Sr.No, [1] Account No, [2] Account Name,
    [3] Denomination, [4] Month Paid Upto, [5] Next RD Installment Due Date
    """
    logger.info(f"PARSING ROW {row_num}: {row}")
    if len(row) < 5:
        raise ValueError(f"Row has only {len(row)} columns, expected at least 5")
    
    # Sr. No
    sr_no = int(row[0])
    
    # Account Number
    account_no = row[1].strip() if row[1] else ""
    if not account_no:
        raise ValueError("Missing account number")
    
    # Account Name
    account_name = row[2].strip() if row[2] else ""
    if not account_name:
        raise ValueError("Missing account name")
    # Clean any residual newlines
    account_name = re.sub(r'\s+', ' ', account_name).strip()
    # Strip footer text that may be embedded in the same cell
    account_name = _strip_footer_from_text(account_name)
    
    # Amount (Denomination)
    amount_inr = _clean_amount(row[3]) if row[3] else 0.0
    
    # Months Paid Upto
    months_str = row[4].strip() if row[4] else "0"
    months_paid_upto = int(months_str) if _is_integer(months_str) else 0
    
    # Installment Due Date (may not exist)
    installment_due_date = None
    if len(row) > 5 and row[5]:
        date_str = row[5].strip()
        if date_str and date_str.lower() not in ("", "none", "null", "-"):
            installment_due_date = _parse_date(date_str)
    
    return PostalRecord(
        sr_no=sr_no,
        account_no=account_no,
        account_name=account_name,
        amount_inr=amount_inr,
        months_paid_upto=months_paid_upto,
        installment_due_date=installment_due_date,
    )


# --- Utility Functions ---

def _clean_cell(cell) -> str:
    """Clean a single cell value."""
    if cell is None:
        return ""
    return str(cell).strip().replace("\n", " ")


def _clean_amount(raw: str) -> float:
    """Clean a denomination string to a float.
    
    '5,000.00 Cr.' → 5000.0
    '500.00 Dr.' → 500.0
    """
    if not raw:
        return 0.0
    cleaned = raw.strip()
    # Remove Cr., Dr. suffixes
    cleaned = re.sub(r'\s*(Cr\.|Dr\.)\s*$', '', cleaned, flags=re.IGNORECASE)
    # Remove commas
    cleaned = cleaned.replace(',', '')
    # Remove any remaining non-numeric characters except dot
    cleaned = re.sub(r'[^\d.]', '', cleaned)
    try:
        return float(cleaned)
    except ValueError:
        logger.warning(f"Could not parse amount: '{raw}'")
        return 0.0


def _parse_date(raw: str) -> Optional[str]:
    """Parse and validate a date string in DD-Mon-YYYY format.
    
    Returns the cleaned date string or None.
    """
    if not raw or not raw.strip():
        return None
    
    cleaned = raw.strip()
    # Match DD-Mon-YYYY pattern (e.g., 05-Feb-2026)
    match = re.match(r'^(\d{1,2})-([A-Za-z]{3})-(\d{4})$', cleaned)
    if match:
        day, month, year = match.groups()
        return f"{day.zfill(2)}-{month.capitalize()}-{year}"
    
    # Try to return as-is if it looks like a date
    if re.match(r'\d', cleaned):
        return cleaned
    
    return None


def _is_header_row(row: list[str]) -> bool:
    """Check if a row is a table header."""
    row_text = " ".join(row).lower()
    header_keywords = ["select", "account no", "account name", "denomination", "deposit accounts"]
    return any(kw in row_text for kw in header_keywords)


def _is_empty_row(row: list[str]) -> bool:
    """Check if a row is completely empty."""
    return all(cell == "" or cell is None for cell in row)


def _is_metadata_row(row: list[str]) -> bool:
    """Check if a row is page metadata or footer content.
    
    Filters out: 'Printed on...', 'Additional Information', 
    government branding, disclaimers, etc.
    """
    row_text = " ".join(row).lower()
    metadata_keywords = [
        "printed on", "page", "select mode", "account id",
        # Footer: "Additional Information" section
        "additional information",
        "the bank can use",
        "generic content",
        "function-specific",
        "customer-specific",
        "service level agreement",
        "terms & conditions",
        "terms and conditions",
        "remittance requests",
        "internet banking",
        "placeholder for displaying",
        # Government branding
        "govt. of india", "govt of india",
        "department of posts",
        "ministry of communication",
        "dop:mig",
    ]
    return any(kw in row_text for kw in metadata_keywords)


def _is_integer(s: str) -> bool:
    """Check if a string is a valid integer."""
    try:
        int(s.strip())
        return True
    except (ValueError, AttributeError):
        return False


def _is_amount(s: str) -> bool:
    """Check if a string looks like a monetary amount."""
    if not s:
        return False
    return bool(re.match(r'^[\d,]+\.?\d*\s*(Cr\.|Dr\.)?$', s.strip(), re.IGNORECASE))


def _is_date(s: str) -> bool:
    """Check if a string looks like a date."""
    if not s:
        return False
    return bool(re.match(r'^\d{1,2}-[A-Za-z]{3}-\d{4}$', s.strip()))
