"""Liveness routes with no domain ownership.

/health and /healthz are unauthenticated probes (see openapi_docs.PUBLIC_PATHS).
"""
from fastapi import APIRouter

from feature_flags import flags

router = APIRouter()


@router.get("/health", tags=["health"])
async def health_check(user_id: str | None = None):
    """Liveness + AppConfig demo flag.

    Optional ``user_id`` query param drives ``rollout_percent`` targeting
    (stable hash). Example: ``GET /health?user_id=alice``.
    """
    ctx = {"user_id": user_id} if user_id else {}
    return {
        "status": "healthy",
        "service": "open-agent-platform-api",
        # AppConfig demo — toggle / ramp via
        # config/feature-flags/okta-one-studio/<env>.json
        "studio_demo_flag": flags().is_enabled(
            "studio_demo_flag",
            default=False,
            context=ctx,
        ),
        "user_id": user_id,
    }


@router.get("/healthz", include_in_schema=False, tags=["health"])
async def healthz():
    # Kubelet probe path — ai-agent chart defaults probes.healthPath to /healthz
    # for db-only services (connections: [db]). Keep minimal; no DB lookup.
    return {"status": "ok"}
