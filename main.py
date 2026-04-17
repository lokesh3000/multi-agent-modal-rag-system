# from fastapi import FastAPI
# from src.api.v1.routes.query import router as query_router

# # Create a FastAPI instance
# app = FastAPI(title="Multimodal RAG API")

# # we will enable rest api endpoint at localhost:8000/
# @app.get("/")
# def read_root():
#     return {
#         "message": "Hello World!"
#     }

# # health check endpoint
# @app.get("/health")
# def health_check():
#     return {
#         "status": "ok"
#     }

# app.include_router(query_router, prefix="/api/v1")

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse
from typing import List

from src.core.db import init_db, list_documents
from src.api.v1.routes.query import router as query_router
from src.ingestion.ingestion import save_upload_and_ingest

# ── App setup ─────────────────────────────────────────────────────────────────
app = FastAPI(title="Multimodal RAG API")

# Initialise RAG DB tables on startup
@app.on_event("startup")
def startup_event():
    init_db()


# ── Root / health ─────────────────────────────────────────────────────────────
@app.get("/")
def read_root():
    return {"message": "Multimodal RAG API is running."}


@app.get("/health")
def health_check():
    return {"status": "ok"}


# ── Query route ───────────────────────────────────────────────────────────────
app.include_router(query_router, prefix="/api/v1")


# ── Admin/Ingestion: upload + ingest one or many PDFs ──────────────────────
@app.post("/admin/upload")
async def upload_pdfs(files: List[UploadFile] = File(...)):
    """Accept one or more PDF uploads, save them, and run ingestion.

    Usage in Postman:
      POST http://localhost:8000/admin/upload
      Body → form-data
        Key: files  (File)  Value: <select PDF>
        Key: files  (File)  Value: <select another PDF>   ← repeat for multi

    Returns a list of ingestion results, one per uploaded file.
    """
    if not files:
        raise HTTPException(status_code=400, detail="No files provided.")

    results = []
    for upload in files:
        if not upload.filename.lower().endswith(".pdf"):
            results.append({
                "filename": upload.filename,
                "status": "error",
                "message": "Only PDF files are supported.",
            })
            continue

        content = await upload.read()
        result = save_upload_and_ingest(upload.filename, content)
        results.append(result)

    return JSONResponse(content={"results": results})


# ── Ingestion alias endpoint ──────────────────────────────────────────────────
@app.post("/api/v1/ingest")
async def ingest_pdfs(files: List[UploadFile] = File(...)):
    """Alias for PDF ingestion at /api/v1/ingest (same as /admin/upload)."""
    if not files:
        raise HTTPException(status_code=400, detail="No files provided.")

    results = []
    for upload in files:
        if not upload.filename.lower().endswith(".pdf"):
            results.append({
                "filename": upload.filename,
                "status": "error",
                "message": "Only PDF files are supported.",
            })
            continue

        content = await upload.read()
        result = save_upload_and_ingest(upload.filename, content)
        results.append(result)

    return JSONResponse(content={"results": results})


# ── Admin: list ingested documents ────────────────────────────────────────────
@app.get("/admin/documents")
def list_ingested_documents():
    """Returns all documents currently ingested in the RAG DB."""
    docs = list_documents()
    # Convert non-serialisable types
    for d in docs:
        d["id"] = str(d["id"])
        if d.get("ingested_at"):
            d["ingested_at"] = str(d["ingested_at"])
    return {"documents": docs}