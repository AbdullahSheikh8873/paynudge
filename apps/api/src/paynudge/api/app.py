"""FastAPI application factory.

Run with: ``uvicorn --factory paynudge.api.app:create_app``. A factory (rather than a module-level
``app``) means importing this module never reads the environment or connects to anything.
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from paynudge import __version__
from paynudge.api.errors import register_error_handlers
from paynudge.api.middleware import request_context
from paynudge.api.routes import (
    auth,
    clients,
    dashboard,
    health,
    invoice_actions,
    invoices,
    public,
)
from paynudge.config import Settings, get_settings
from paynudge.logs import configure_logging
from paynudge.mailer import build_sender
from paynudge.metrics import start_metrics_server

log = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.service_name, settings.log_level)
    if settings.app_env == "prod" and not settings.support_email:
        raise RuntimeError("SUPPORT_EMAIL must be set when APP_ENV is prod")

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        metrics_server = None
        if settings.metrics_enabled:
            metrics_server, _thread = start_metrics_server(settings.metrics_port)
        log.info(
            "api started",
            extra={
                "app_env": settings.app_env,
                "version": __version__,
                "metrics_port": settings.metrics_port if settings.metrics_enabled else None,
            },
        )
        yield
        if metrics_server is not None:
            metrics_server.shutdown()
            metrics_server.server_close()
        log.info("api stopped")

    app = FastAPI(
        title="PayNudge API",
        version=__version__,
        contact={"email": settings.support_email} if settings.support_email else None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.email_sender = build_sender(settings)
    app.middleware("http")(request_context)
    if settings.trusted_proxies:
        # Added last, so it runs first: request.client becomes the browser's address, taken from
        # X-Forwarded-For only when the sender is a trusted proxy (ADR 0013). uvicorn's own
        # handling of the header is switched off in the Dockerfile, so this is the only place.
        app.add_middleware(ProxyHeadersMiddleware, trusted_hosts=settings.trusted_proxies)
    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(clients.router)
    app.include_router(invoices.router)
    app.include_router(invoice_actions.router)
    app.include_router(public.router)
    app.include_router(dashboard.router)
    return app
