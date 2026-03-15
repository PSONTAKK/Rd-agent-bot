"""PDF Extractor Agent — orchestrates the extraction pipeline."""

import time
import logging
from pathlib import Path

from agents.base import BaseAgent, AgentTask, AgentResult, TaskStatus
from .parser import extract_records
from .schemas import ExtractionResult

logger = logging.getLogger(__name__)


class PDFExtractorAgent(BaseAgent):
    """Agent that extracts deposit account data from Department of Posts PDFs.
    
    Pipeline:
    1. Parse PDF tables with pdfplumber (rule-based, zero cost)
    2. Merge multi-line names
    3. Clean amounts and dates
    4. Validate with Pydantic schemas
    5. Return structured JSON
    
    Future: Can be extended with AI cleanup for scanned/image PDFs.
    """
    
    name = "pdf-extractor"
    description = "Extracts deposit account data from Department of Posts PDFs"
    version = "1.0.0"
    
    async def execute(self, task: AgentTask) -> AgentResult:
        """Execute PDF extraction.
        
        Args:
            task: AgentTask with input_data = path to PDF file.
            
        Returns:
            AgentResult with data = ExtractionResult dict.
        """
        start_time = time.time()
        pdf_path = Path(task.input_data)
        
        logger.info(f"Starting extraction from: {pdf_path.name}")
        
        if not pdf_path.exists():
            return AgentResult(
                task_id=task.task_id,
                status=TaskStatus.FAILED,
                errors=[f"File not found: {pdf_path}"]
            )
        
        if not pdf_path.suffix.lower() == ".pdf":
            return AgentResult(
                task_id=task.task_id,
                status=TaskStatus.FAILED,
                errors=[f"Not a PDF file: {pdf_path.name}"]
            )
        
        try:
            # Run the extraction pipeline
            records, issues = extract_records(pdf_path)
            
            elapsed_ms = (time.time() - start_time) * 1000
            
            # Build result
            extraction_result = ExtractionResult(
                total_records=len(records),
                records=records,
                processing_time_ms=round(elapsed_ms, 2),
                issues=issues,
                source_file=pdf_path.name,
            )
            
            logger.info(
                f"Extraction complete: {len(records)} records in {elapsed_ms:.0f}ms "
                f"({len(issues)} issues)"
            )
            
            return AgentResult(
                task_id=task.task_id,
                status=TaskStatus.COMPLETED,
                data=extraction_result.model_dump(),
                errors=issues,
                metadata={
                    "total_records": len(records),
                    "processing_time_ms": round(elapsed_ms, 2),
                    "source_file": pdf_path.name,
                }
            )
            
        except Exception as e:
            logger.exception(f"Extraction failed for {pdf_path.name}")
            return AgentResult(
                task_id=task.task_id,
                status=TaskStatus.FAILED,
                errors=[f"Extraction failed: {str(e)}"]
            )
