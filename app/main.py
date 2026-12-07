"""FastAPI application: roofline API, static frontend, Prometheus metrics."""

import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.roofline import analyze

STATIC_DIR = Path(__file__).parent / "static"

HTTP_REQUESTS = Counter(
    "http_requests",
    "Total HTTP requests by method, route template and status code.",
    ["method", "route", "status"],
)
HTTP_DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds by method and route template.",
    ["method", "route"],
)
ANALYSES = Counter(
    "roofline_analyses",
    "Successful roofline analyses.",
)
BOTTLENECK = Counter(
    "roofline_bottleneck",
    "Roofline analyses by limiting resource.",
    ["bottleneck"],
)
for _kind in ("memory", "compute"):
    BOTTLENECK.labels(bottleneck=_kind)


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    peak_tflops: float = Field(gt=0, le=100_000, allow_inf_nan=False)
    memory_bandwidth_gbps: float = Field(gt=0, le=1_000_000, allow_inf_nan=False)
    arithmetic_intensity: float = Field(gt=0, le=1_000_000, allow_inf_nan=False)

    @field_validator(
        "peak_tflops",
        "memory_bandwidth_gbps",
        "arithmetic_intensity",
        mode="before",
    )
    @classmethod
    def reject_bool(cls, value: object) -> object:
        # JSON true/false would otherwise coerce to 1.0/0.0 via float().
        if isinstance(value, bool):
            raise ValueError("must be a number, not a boolean")
        return value


app = FastAPI(title="GPU Roofline Lab")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    # The default handler echoes the offending input back; a non-finite float
    # such as Infinity cannot be JSON-encoded and would turn a 422 into a 500.
    detail = [
        {"type": e.get("type"), "loc": list(e.get("loc", ())), "msg": e.get("msg")}
        for e in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": detail})


@app.middleware("http")
async def record_metrics(request: Request, call_next):
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        route = request.scope.get("route")
        route_label = getattr(route, "path", None) or "unmatched"
        HTTP_DURATION.labels(request.method, route_label).observe(
            time.perf_counter() - start
        )
        HTTP_REQUESTS.labels(request.method, route_label, str(status)).inc()


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html", media_type="text/html")


@app.post("/api/analyze")
def analyze_endpoint(body: AnalyzeRequest) -> dict:
    try:
        result = analyze(
            body.peak_tflops, body.memory_bandwidth_gbps, body.arithmetic_intensity
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    ANALYSES.inc()
    BOTTLENECK.labels(bottleneck=result["bottleneck"]).inc()
    return result


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
