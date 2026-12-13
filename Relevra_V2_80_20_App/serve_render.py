"""Serve the V2 80/20 app behind Render's HTTPS endpoint."""

import logging
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from starlette.middleware.trustedhost import TrustedHostMiddleware
import uvicorn

from account_store import ROOT, Store
from api import create_app
from model_v2 import verify_model


class RenderHTTPS:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            scope = dict(scope, scheme="https")
        await self.app(scope, receive, send)


def has_mounted_data_directory(directory):
    """Check that the configured database directory is a disk mount point."""
    directory = Path(directory).resolve()
    try:
        with open("/proc/self/mountinfo", encoding="utf-8") as mounts:
            for line in mounts:
                info, filesystem = line.split(" - ", 1)
                if filesystem.split()[0] in {"tmpfs", "ramfs", "overlay"}:
                    continue
                mount = info.split()[4]
                mount = Path(re.sub(r"\\([0-7]{3})", lambda match: chr(int(match[1], 8)), mount))
                if mount != Path("/") and mount == directory:
                    return True
    except OSError:
        return False
    return False


def create_render_app():
    verify_model()
    data_directory = Path(os.environ.get("RELEVRA_DATA_DIR", ROOT / "data"))
    database_url = os.getenv("DATABASE_URL")
    registration_available = True
    if os.environ.get("RENDER") == "true" and not database_url:
        registration_available = has_mounted_data_directory(data_directory)
        if not registration_available:
            logging.getLogger("uvicorn.error").error(
                "Registration disabled: set DATABASE_URL or mount a disk for RELEVRA_DATA_DIR=%s",
                data_directory,
            )
    app = create_app(
        store=Store(data_directory / "relevra.sqlite3", database_url=database_url),
        google_config={},
        registration_available=registration_available,
    )
    public = os.getenv("RENDER_EXTERNAL_URL")
    if not public:
        return app
    url = urlsplit(public)
    if url.scheme != "https" or not url.hostname:
        raise ValueError("RENDER_EXTERNAL_URL must be an HTTPS URL.")
    return TrustedHostMiddleware(RenderHTTPS(app), allowed_hosts=[url.hostname])


if __name__ == "__main__":
    uvicorn.run(create_render_app(), host="0.0.0.0", port=int(os.getenv("PORT", "10000")),
                workers=1, proxy_headers=False, access_log=False)
