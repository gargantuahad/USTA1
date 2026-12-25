"""Facts about this deployment, error reports from browsers, and the scheduler's entry point."""

import json
import secrets
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status

from app.api.rate_limit import rate_limit
from app.api.v1.endpoints.media import read_limited
from app.application.errors import record_error
from app.core.config import settings
from app.core.logging import request_id
from app.schemas.operations import ClientError, SiteInfo
from app.worker import run_due_jobs

router = APIRouter()

MAX_REPORT_BYTES = 16 * 1024


@router.get("/site", response_model=SiteInfo)
async def site_info() -> SiteInfo:
    return SiteInfo(
        currency=settings.CURRENCY,
        test_payments=settings.PAYMENT_PROVIDER == "fake",
        email_verification=settings.REQUIRE_EMAIL_VERIFICATION,
        email_enabled=settings.email_enabled,
    )


@router.post(
    "/client-errors",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(rate_limit("client-errors", limit=20, window_seconds=300))],
)
async def report_client_error(error: ClientError) -> None:
    await record_error("browser", error.message, error.path, request_id.get())


@router.post(
    "/csp-reports",
    status_code=status.HTTP_204_NO_CONTENT,
    include_in_schema=False,
    dependencies=[Depends(rate_limit("csp-reports", limit=20, window_seconds=300))],
)
async def report_csp_violation(request: Request) -> None:
    """Where browsers send Content-Security-Policy violations (the policy's report-uri). The format
    is the browser's, so it is read defensively and only two fields are kept."""
    try:
        body: Any = json.loads(await read_limited(request, MAX_REPORT_BYTES))
        report = body["csp-report"]
        directive = str(report.get("effective-directive") or report.get("violated-directive"))[:100]
        blocked = str(report.get("blocked-uri"))[:200].split("?")[0]
        page = str(report.get("document-uri"))[:300]
    except (ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Not a CSP report") from None
    if blocked.split(":")[0].endswith("extension"):
        return  # the visitor's browser extension, not our page
    await record_error("csp", f"{directive} blocked {blocked}", page, request_id.get())


@router.get("/internal/jobs", include_in_schema=False)
async def run_jobs(authorization: Annotated[str | None, Header()] = None) -> dict[str, Any]:
    """Run the background jobs that are due. For the host's scheduler, which sends CRON_SECRET."""
    if not settings.CRON_SECRET:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    expected = f"Bearer {settings.CRON_SECRET}"
    if not secrets.compare_digest((authorization or "").encode(), expected.encode()):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authorized")
    return {"finished": await run_due_jobs()}
