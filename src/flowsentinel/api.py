"""FlowSentinel HTTP API. Run: uvicorn flowsentinel.api:app --port 8000"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from flowsentinel import service


@asynccontextmanager
async def lifespan(app):
    service.get_agent()  # load the models once at start-up
    yield


app = FastAPI(title="FlowSentinel", version="1.0", lifespan=lifespan,
              description="Predict integration flow failures before they reach production.")


class FlowIn(BaseModel):
    xml: str = Field(..., description="The XML of one Mule flow file")
    name: str = "flow.xml"
    summary: bool = True


class AskIn(BaseModel):
    query: str = Field(..., min_length=3, max_length=500)
    k: int = Field(3, ge=1, le=10)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/analyze")
def analyze(body: FlowIn):
    """Find faults (models + rules). Changes nothing."""
    try:
        return service.analyze_xml(body.xml, body.name)
    except service.BadXML as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@app.post("/review")
def review(body: FlowIn):
    """Full agent run: find, retrieve evidence, fix, verify. Returns report, diff and patched XML."""
    try:
        return service.review_xml(body.xml, body.name, body.summary)
    except service.BadXML as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@app.post("/ask")
def ask(body: AskIn):
    """Search the incident knowledge base with a plain-language symptom."""
    return {"results": service.ask(body.query, body.k)}