"""Starts the app and connects its parts. The API itself is in app/api/."""
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import DataError
from starlette.concurrency import run_in_threadpool
from starlette.routing import Route

from . import config, files, mcp_server
from .agents import ranking_runs
from .api import auth, candidates, inbox, openings, ranking, users
from .api.access import user_from_request
from .database import check_ready
from .services import accounts, errors


@asynccontextmanager
async def lifespan(app):
    """Runs once when the server starts (before yield) and once when it stops (after yield)."""
    ranking_runs.continue_unfinished()
    async with mcp_server.endpoint.running():
        yield
    ranking_runs.stop()


app = FastAPI(title="Beyond Hire", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
check_ready()
files.check_ready()
accounts.bootstrap_admin()


# These work without signing in
PUBLIC_PATHS = {"/api/auth/login", "/api/auth/forgot"}
# All that someone with a temporary password can use until they choose their own
TEMP_PASSWORD_PATHS = PUBLIC_PATHS | {"/api/me", "/api/me/password", "/api/auth/logout"}


@app.middleware("http")
async def auth_gate(request: Request, call_next):
    """Every /api/ call needs a signed-in user, except signing in or asking for a new password. The pages hold no data, so anyone can load them."""
    path = request.url.path
    is_api = path.startswith("/api/")
    if is_api:
        request.state.user = await run_in_threadpool(user_from_request, request)
        if not request.state.user and path not in PUBLIC_PATHS:
            return JSONResponse({"detail": "Please sign in"}, status_code=401)
        if request.state.user and request.state.user["must_change"] and path not in TEMP_PASSWORD_PATHS:
            return JSONResponse({"detail": "Choose your own password first"}, status_code=403)
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    if is_api or path == "/mcp":
        resp.headers.setdefault("Cache-Control", "no-store")
    return resp


@app.exception_handler(DataError)
async def bad_value(request: Request, exc: DataError):
    """Postgres refused a value, e.g. a number that is too big for its column."""
    return JSONResponse({"detail": "One of the values is not valid"}, status_code=400)


@app.exception_handler(errors.Refused)
async def refused(request: Request, exc: errors.Refused):
    """The rules in app/services/ said no."""
    status = {errors.NotFound: 404, errors.NotAllowed: 403, errors.TooMany: 429}.get(type(exc), 400)
    return JSONResponse({"detail": str(exc)}, status_code=status)


@app.get("/healthz")
def healthz():
    return {"ok": True}


# ---------------- the API ----------------
for part in (auth, users, openings, candidates, ranking, inbox):
    app.include_router(part.router)


# ---------------- MCP server ----------------
app.router.routes.append(Route("/mcp", mcp_server.endpoint))  # not under /api/: it has its own token instead of a sign-in


# ---------------- React app ----------------
# Keep this last: the second route answers every address the routes above didn't.
app.mount("/assets", StaticFiles(directory=config.FRONTEND_DIR / "assets", check_dir=False), name="assets")


@app.get("/{path:path}")
def react_app(path: str):
    """Every page is the same index.html; React reads the address and shows the right one."""
    if path.startswith("api/"):
        raise HTTPException(404, "Not found")
    index = config.FRONTEND_DIR / "index.html"
    if not index.is_file():
        raise HTTPException(503, "The React app isn't built yet. In the frontend folder, run: npm install, then npm run build")
    # no-cache: check for a new version on every visit, so people get updates straight after a deploy
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
