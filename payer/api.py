"""Loopback-only website. No Spark, raw records or arbitrary table queries here."""
from typing import Annotated, Literal

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .common import HOME
from .review import review
from .store import Expired, Unavailable, bundle, opened, rows

WEB = HOME / "payer/web"
Month = Annotated[str, Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]
Code = Annotated[str, Field(pattern=r"^[A-Za-z0-9 _-]{1,64}$")]


class Scope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: Literal["hapi", "demo"] = "hapi"
    snapshot_id: Annotated[str, Field(pattern="^[a-f0-9]{24}$")] | None = None


class Dates(Scope):
    start: Month | None = None
    end: Month | None = None

    @model_validator(mode="after")
    def ordered(self):
        if self.start and self.end and self.end < self.start:
            raise ValueError("End month precedes start month")
        return self


class Claims(Dates):
    status: Code | None = None
    outcome: Code | None = None
    claim_type: Code | None = None


class Financials(Dates):
    metric_code: Code = "REPORTED_PAYMENT"
    currency: Annotated[str, Field(pattern="^[A-Z]{3}$")] = "USD"


class Providers(Dates):
    provider_type: Code | None = None
    limit: int = Field(default=100, ge=1, le=1000)
    cursor: int = Field(default=0, ge=0, le=50000)


class Services(Dates):
    service_group: Code | None = None


class Quality(Scope):
    rule_code: Code | None = None
    severity: Literal["WARNING","ERROR","INFO"] | None = None


def make_app(base=HOME / "data"):
    app = FastAPI(title="FHIR Claims Intelligence", version="2.0.0", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost","127.0.0.1"])

    @app.exception_handler(RequestValidationError)
    async def bad_parameters(_, exc):
        # Never reflect values supplied to filters or unknown fields.
        return JSONResponse({"detail":"Invalid request parameters"}, status_code=422)

    @app.middleware("http")
    async def local_content(request: Request, call_next):
        origin = request.headers.get("origin")
        host = request.headers.get("host", "")
        blocked = (origin and origin != "http://" + host) or request.headers.get("sec-fetch-site") == "cross-site"
        if blocked:
            r = JSONResponse({"detail":"Same-origin access only"}, status_code=403)
        else:
            r = await call_next(request)
        r.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        r.headers["Referrer-Policy"] = "no-referrer"
        r.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        r.headers["X-Frame-Options"] = "DENY"
        r.headers["Content-Security-Policy"] = ("default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                                 "object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        r.headers["Cache-Control"] = "no-store"
        r.headers["X-Content-Type-Options"] = "nosniff"
        return r

    @app.exception_handler(Unavailable)
    async def no_data(_, exc):
        return JSONResponse({"detail":"No validated release available for this source"}, status_code=503)

    @app.exception_handler(Expired)
    async def expired(_, exc):
        return JSONResponse({"detail":"Refresh the dashboard to use the latest snapshot"}, status_code=409)

    @app.get("/", include_in_schema=False)
    def page():
        return FileResponse(WEB / "index.html")

    @app.get("/ui.css", include_in_schema=False)
    def style():
        return FileResponse(WEB / "ui.css", media_type="text/css")

    @app.get("/ui.js", include_in_schema=False)
    def script():
        return FileResponse(WEB / "ui.js", media_type="text/javascript")

    @app.get("/health/ready")
    def ready(q: Annotated[Scope, Query()]):
        with opened(base, q.source, q.snapshot_id) as (_, meta):
            return dict(status="ready", source=q.source, snapshot_id=meta["snapshot_id"])

    @app.get("/api/v1/snapshot")
    def snapshot(q: Annotated[Scope, Query()]):
        with opened(base, q.source, q.snapshot_id) as (db, meta):
            return {**meta, "currencies": [x[0] for x in db.execute("SELECT DISTINCT currency FROM financials")],
                    "billing_months": [x[0] for x in db.execute("SELECT DISTINCT billing_month FROM claims ORDER BY 1")]}

    @app.get("/api/v1/panels")
    def panels(q: Annotated[Scope, Query()]):
        data = bundle(base, q.source, q.snapshot_id)
        return {**data, "review": review(data)}

    @app.get("/api/v1/review")
    def operations(q: Annotated[Scope, Query()]):
        data = bundle(base, q.source, q.snapshot_id)
        return {"meta": data["meta"], **review(data)}

    def response(panel, q):
        filters = q.model_dump(exclude={"source","snapshot_id","start","end","limit","cursor"}, exclude_none=True)
        with opened(base, q.source, q.snapshot_id) as (db, meta):
            result = rows(db, panel, filters, getattr(q,"start",None), getattr(q,"end",None),
                          getattr(q,"limit",50000), getattr(q,"cursor",0))
            status = "available" if result else "empty"
            if panel == "financials" and not db.execute(
                    "SELECT 1 FROM financials WHERE metric_code=? AND currency=? LIMIT 1",
                    (q.metric_code, q.currency)).fetchone():
                status = "unavailable"
            basis = "service_month" if panel=="services" else "billing_month" if isinstance(q, Dates) else "snapshot"
            return dict(meta=meta, filters=q.model_dump(exclude_none=True), time_basis=basis, status=status,
                        rows=result, next_cursor=(q.cursor + q.limit if isinstance(q, Providers)
                                                 and len(result) == q.limit else None))

    @app.get("/api/v1/claims")
    def claims(q: Annotated[Claims, Query()]):
        return response("claims", q)

    @app.get("/api/v1/financials")
    def financials(q: Annotated[Financials, Query()]):
        return response("financials", q)

    @app.get("/api/v1/services")
    def services(q: Annotated[Services, Query()]):
        return response("services", q)

    @app.get("/api/v1/providers")
    def providers(q: Annotated[Providers, Query()]):
        return response("providers", q)

    @app.get("/api/v1/utilization")
    def utilization(q: Annotated[Scope, Query()]):
        return response("utilization", q)

    @app.get("/api/v1/quality")
    def quality(q: Annotated[Quality, Query()]):
        return response("quality", q)

    return app
