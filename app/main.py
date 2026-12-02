"""HTTP API and web page.

  POST /api/audit        {"url": "...", "max_pages": 50} -> full audit as JSON
  GET  /api/audits       recent audits
  GET  /api/audits/{id}  one saved audit
  GET  /                 simple web page
  GET  /docs             interactive API docs (built into FastAPI)
"""
import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from app import db
from app.audit import InvalidURL, SiteUnreachable, run_audit

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")

app = FastAPI(title="SEO Audit Assistant", version="1.0.0")


class AuditRequest(BaseModel):
    url: str = Field(min_length=3, max_length=2000, examples=["https://obsidian.md"])
    max_pages: int = Field(default=50, ge=1, le=50)


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": code, "message": message})


@app.exception_handler(RequestValidationError)
async def bad_request(_req: Request, exc: RequestValidationError):
    problems = "; ".join(f"{'.'.join(str(p) for p in e['loc'][1:]) or 'body'}: {e['msg']}" for e in exc.errors())
    return error(422, "invalid_request", problems)


@app.exception_handler(InvalidURL)
async def invalid_url(_req: Request, exc: InvalidURL):
    return error(422, "invalid_url", str(exc))


@app.exception_handler(SiteUnreachable)
async def unreachable(_req: Request, exc: SiteUnreachable):
    return error(502, "site_unreachable", str(exc))


@app.exception_handler(Exception)
async def unexpected(_req: Request, exc: Exception):
    log.exception("Unhandled error")
    return error(500, "internal_error", "Something went wrong; see the server log.")


@app.post("/api/audit")
async def audit(req: AuditRequest):
    log.info("Audit requested: %s (max %d pages)", req.url, req.max_pages)
    report = await run_audit(req.url, req.max_pages)
    log.info("Audit %s done: %s pages, score %s, actions from %s", report["id"], report["pages_crawled"],
             report["overall_score"], report["action_plan"]["source"])
    return report


@app.get("/api/audits")
def recent_audits():
    return db.list_audits()


@app.get("/api/audits/{audit_id}")
def saved_audit(audit_id: int):
    report = db.get_audit(audit_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Audit not found")
    return report


@app.get("/", include_in_schema=False)
def page():
    return FileResponse(Path(__file__).parent / "static" / "index.html")
