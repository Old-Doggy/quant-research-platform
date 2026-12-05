"""HTTP entry point. Run with uvicorn api.main:app --port 8600."""
import re
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from api.routers import data_import, datasets, experiments, health, market_update, runs, showcase, threads, watch
from api.routers import factors


app = FastAPI(title='Quant Research API', version='0.1.0')
app.add_middleware(CORSMiddleware, allow_origin_regex=r'https?://(?:localhost|127\.0\.0\.1)(?::[0-9]+)?',
                   allow_methods=['GET'], allow_headers=['*'])
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=3)
hashed_asset = re.compile(r'/assets/[^/]+-[A-Za-z0-9_-]{8}\.[A-Za-z0-9]+')


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException):
    detail = exc.detail if isinstance(exc.detail, dict) else {'code': f'HTTP_{exc.status_code}', 'message': str(exc.detail)}
    return JSONResponse(status_code=exc.status_code, content={'error': {**detail, 'detail': {}}})


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={'error': {'code': 'INVALID_REQUEST', 'message': '请求参数无效', 'detail': {}}})


@app.middleware('http')
async def response_headers(request: Request, call_next):
    response = await call_next(request)
    if response.headers.get('content-type') == 'application/json':
        response.headers['content-type'] = 'application/json; charset=utf-8'
    if response.status_code in (200, 304) and 'etag' in response.headers and hashed_asset.fullmatch(request.url.path):
        response.headers['cache-control'] = 'public, max-age=31536000, immutable'
    return response


app.router.routes.extend(health.router.routes)
app.router.routes.extend(runs.router.routes)
app.include_router(data_import.router)
app.router.routes.extend(datasets.router.routes)
app.router.routes.extend(threads.router.routes)
app.router.routes.extend(experiments.router.routes)
app.router.routes.extend(watch.router.routes)
app.include_router(showcase.router)
app.include_router(market_update.router)
app.include_router(factors.router)

dist = Path(__file__).resolve().parents[1] / 'web' / 'dist'
if (dist / 'index.html').is_file():
    # BrowserRouter deep links must load the same shell as the home page.
    def web_shell():
        return FileResponse(dist / 'index.html')

    for path in ('/overview', '/portfolio', '/threads/{thread_id}', '/runs/{run_id}',
                 '/strategy', '/factors', '/watch', '/data', '/experiments', '/showcase',
                 '/showcase/{project_id}', '/reports/{run_id}'):
        app.add_api_route(path, web_shell, methods=['GET', 'HEAD'], include_in_schema=False)
    app.mount('/', StaticFiles(directory=dist, html=True), name='web')
