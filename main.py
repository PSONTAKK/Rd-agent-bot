"""Rd-agent-bot — FastAPI application entry point."""

import logging
import shutil
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from agents import registry, AgentTask
from agents.pdf_extractor import PDFExtractorAgent
from database import init_db, save_task, update_task, get_task, get_all_tasks
from config import UPLOAD_DIR

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("rd-agent-bot")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup/shutdown events."""
    # Startup
    logger.info("🚀 Rd-agent-bot starting up...")
    await init_db()
    
    # Register agents
    registry.register(PDFExtractorAgent())
    logger.info(f"📋 Registered agents: {[a['name'] for a in registry.list_all()]}")
    
    yield
    
    # Shutdown
    logger.info("👋 Rd-agent-bot shutting down...")


app = FastAPI(
    title="Rd-agent-bot",
    description="Multi-AI Agent System — PDF Data Extraction",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files
STATIC_DIR = Path(__file__).parent / "static"
STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# --- Routes ---

@app.get("/", response_class=FileResponse)
async def serve_ui():
    """Serve the web UI."""
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="UI not found")
    return FileResponse(str(index_path))


@app.post("/api/upload")
async def upload_pdf(file: UploadFile = File(...)):
    """Upload a PDF and run extraction.
    
    Returns the task ID and extraction results.
    """
    # Validate file type
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted")
    
    # Save uploaded file
    UPLOAD_DIR.mkdir(exist_ok=True)
    file_path = UPLOAD_DIR / file.filename
    
    try:
        with open(file_path, "wb") as f:
            content = await file.read()
            f.write(content)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save file: {str(e)}")
    
    # Create task
    task = AgentTask(
        agent_name="pdf-extractor",
        input_data=str(file_path),
        metadata={"original_filename": file.filename}
    )
    
    # Save to DB
    await save_task(task.task_id, task.agent_name, file.filename)
    
    # Dispatch to agent
    result = await registry.dispatch(task)
    
    # Update DB with results
    await update_task(
        task_id=task.task_id,
        status=result.status.value,
        result=result.data,
        errors=result.errors,
        metadata=result.metadata,
    )
    
    return JSONResponse(content={
        "task_id": task.task_id,
        "status": result.status.value,
        "data": result.data,
        "errors": result.errors,
    })


@app.get("/api/results/{task_id}")
async def get_results(task_id: str):
    """Get extraction results by task ID."""
    task = await get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return JSONResponse(content=task)


@app.get("/api/tasks")
async def list_tasks():
    """List recent extraction tasks."""
    tasks = await get_all_tasks()
    return JSONResponse(content={"tasks": tasks})


@app.get("/api/agents")
async def list_agents():
    """List all registered agents."""
    return JSONResponse(content={"agents": registry.list_all()})


@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "agents": len(registry.list_all())}
