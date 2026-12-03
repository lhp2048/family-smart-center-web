from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

import tempfile

from fastapi import Body, Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from server.deploy.portal_products import build_portal_products
from server.deploy.service_registry import build_portal_services
from server.deploy.skills import SkillInstallError, install_product_skill
from server.static_root import STATIC_NO_CACHE, resolve_static_root, should_disable_cache
from server.deploy.records import list_installed, remove_record
from server.deploy.admin_auth import DEFAULT_ADMIN_PASSWORD, verify_admin_password
from server.deploy.restart_service import (
    RestartError,
    restart_fields_for_record,
    restart_product_service,
    stop_product_service,
)
from server.deploy.service import (
    analyze_package,
    get_active_deploy_job,
    get_apply_job_status,
    start_apply_job,
)
from server.deploy.host_status import build_host_status, mark_portal_started
from server.deploy.tunnel_control import TunnelControl, TunnelRequestError, load_tunnel_settings
from server.portal_config import (
    atomic_write_json,
    ensure_config,
    load_json,
    validate_config,
)


def create_app() -> FastAPI:
    import os

    root = Path(os.environ.get("PORTAL_ROOT", Path(__file__).resolve().parents[1]))
    config_path = root / "site-config.json"
    example_path = root / "site-config.example.json"
    ensure_config(config_path, example_path)

    def portal_root() -> Path:
        return root

    def require_admin(
        x_portal_admin_password: Optional[str] = Header(default=None),
    ) -> None:
        if not verify_admin_password(x_portal_admin_password):
            raise HTTPException(status_code=403, detail="invalid admin password")

    app = FastAPI(title="Family Smart Center Web Portal", version="0.3.0")
    mark_portal_started()

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["GET", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.get("/api/portal-config")
    def get_portal_config() -> dict[str, Any]:
        try:
            ensure_config(config_path, example_path)
            data = load_json(config_path)
            return {"ok": True, "data": data}
        except Exception as exc:
            return JSONResponse(
                status_code=500,
                content={"ok": False, "error": str(exc)},
            )

    @app.put("/api/portal-config")
    def put_portal_config(
        payload: dict[str, Any],
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        try:
            validate_config(payload)
            if payload.get("defaultHome") not in ("marketing", "portal"):
                raise ValueError("defaultHome must be 'marketing' or 'portal'")
            stored = {"defaultHome": payload["defaultHome"]}
            atomic_write_json(config_path, stored)
            return {"ok": True, "data": stored}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/v1/portal/products")
    def portal_products(request: Request) -> dict[str, Any]:
        return {
            "ok": True,
            "data": build_portal_products(
                root,
                config_path,
                example_path,
                host_header=request.headers.get("host"),
            ),
        }

    @app.get("/api/v1/portal/services")
    def portal_services(request: Request) -> dict[str, Any]:
        return {
            "ok": True,
            "data": build_portal_services(root, request.headers.get("host")),
        }

    @app.post("/api/v1/portal/products/{product_id}/skills/install")
    def portal_install_skill(
        product_id: str,
        target: str = Form(...),
        skillId: str = Form(default=""),
        _: None = Depends(require_admin),
    ) -> JSONResponse:
        try:
            result = install_product_skill(
                root,
                product_id,
                target=target.strip(),
                skill_id=skillId.strip() or None,
            )
            return JSONResponse(status_code=200, content=result)
        except SkillInstallError as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": str(exc), "logs": exc.logs},
            )

    @app.get("/api/v1/deploy/installed")
    def deploy_installed() -> dict[str, Any]:
        items = list_installed(root)
        data = [{**item, **restart_fields_for_record(root, item)} for item in items]
        return {"ok": True, "data": data}

    @app.post("/api/v1/deploy/analyze")
    async def deploy_analyze(
        localPath: str = Form(default=""),
        file: Optional[UploadFile] = File(default=None),
        _: None = Depends(require_admin),
    ) -> JSONResponse:
        result = analyze_package(
            root,
            upload=file if file and file.filename else None,
            local_path=localPath.strip() or None,
        )
        status = 200 if result.get("ok") else 400
        return JSONResponse(status_code=status, content=result)

    @app.post("/api/v1/deploy/apply")
    async def deploy_apply(
        stagingId: str = Form(default=""),
        action: str = Form(default=""),
        installDir: str = Form(default=""),
        port: Optional[int] = Form(default=None),
        localPath: str = Form(default=""),
        file: Optional[UploadFile] = File(default=None),
        _: None = Depends(require_admin),
    ) -> JSONResponse:
        if not installDir.strip() and not stagingId.strip():
            raise HTTPException(status_code=400, detail="installDir is required")

        upload_path: str | None = None
        if file is not None and file.filename:
            temp_dir = Path(tempfile.mkdtemp(prefix="family-portal-upload-"))
            try:
                saved = temp_dir / (file.filename or "package.zip")
                total = 0
                with saved.open("wb") as handle:
                    while True:
                        chunk = await file.read(1024 * 1024)
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > 512 * 1024 * 1024:
                            raise HTTPException(status_code=400, detail="zip 文件过大")
                        handle.write(chunk)
                upload_path = str(saved)
            finally:
                try:
                    await file.close()
                except Exception:
                    pass

        result = start_apply_job(
            root,
            staging_id=stagingId.strip() or None,
            local_path=localPath.strip() or None,
            upload_path=upload_path,
            install_dir=installDir.strip(),
            port=port,
            action=action.strip() or None,
        )
        status = 200 if result.get("ok") else 400
        return JSONResponse(status_code=status, content=result)

    @app.get("/api/v1/deploy/jobs/{job_id}")
    def deploy_job_status(
        job_id: str,
        logOffset: int = 0,
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        return get_apply_job_status(root, job_id, log_offset=logOffset)

    @app.get("/api/v1/deploy/jobs/active")
    def deploy_active_job(_: None = Depends(require_admin)) -> dict[str, Any]:
        active = get_active_deploy_job(root)
        if not active:
            return {"ok": True, "job": None}
        return {"ok": True, "job": active}

    @app.delete("/api/v1/deploy/installed/{product_id}")
    def deploy_remove_record(
        product_id: str,
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        if not remove_record(root, product_id):
            raise HTTPException(status_code=404, detail="record not found")
        return {"ok": True}

    static_root = resolve_static_root(root)
    app.state.portal_root = root
    app.state.static_root = static_root

    class NoCacheStaticMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request: Request, call_next) -> Response:
            response = await call_next(request)
            if should_disable_cache(request.url.path):
                response.headers["Cache-Control"] = STATIC_NO_CACHE
                response.headers["Pragma"] = "no-cache"
            return response

    app.add_middleware(NoCacheStaticMiddleware)

    @app.post("/api/v1/portal/services/{product_id}/stop")
    def portal_stop_service(
        product_id: str,
        _: None = Depends(require_admin),
    ) -> JSONResponse:
        try:
            result = stop_product_service(root, product_id.strip())
            return JSONResponse(status_code=200, content=result)
        except RestartError as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": str(exc), "logs": exc.logs},
            )

    @app.post("/api/v1/portal/services/{product_id}/restart")
    def portal_restart_service(
        product_id: str,
        _: None = Depends(require_admin),
    ) -> JSONResponse:
        try:
            result = restart_product_service(root, product_id.strip())
            return JSONResponse(status_code=200, content=result)
        except RestartError as exc:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "error": str(exc), "logs": exc.logs},
            )

    @app.get("/api/v1/portal/auth-status")
    def portal_auth_status(
        x_portal_admin_password: Optional[str] = Header(default=None),
    ) -> dict[str, Any]:
        candidate = x_portal_admin_password
        if candidate is None or str(candidate).strip() == "":
            candidate = DEFAULT_ADMIN_PASSWORD
        authenticated = verify_admin_password(candidate)
        return {
            "ok": True,
            "authenticated": authenticated,
            "needsPassword": not authenticated,
        }

    @app.get("/api/v1/portal/meta")
    def portal_meta() -> dict[str, Any]:
        portal_version: str | None = None
        manifest_path = root / "product.json"
        if manifest_path.is_file():
            try:
                portal_version = json.loads(manifest_path.read_text(encoding="utf-8")).get("version")
            except (json.JSONDecodeError, OSError):
                portal_version = None
        return {
            "ok": True,
            "data": {
                "portalRoot": str(root.resolve()),
                "staticRoot": str(static_root.resolve()),
                "devMode": os.environ.get("PORTAL_DEV", "") == "1",
                "portalVersion": portal_version,
            },
        }

    def open_tunnel(config: str | None = None) -> TunnelControl:
        control = TunnelControl(root, load_tunnel_settings())
        if config and str(config).strip():
            return control.for_config(str(config))
        return control

    def tunnel_call(action):
        try:
            return action()
        except TunnelRequestError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc) or "读取隧道配置失败") from exc

    @app.get("/api/v1/tunnel/services")
    def tunnel_services(
        config: str | None = None,
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        return tunnel_call(lambda: open_tunnel(config).list_services())

    @app.get("/api/v1/tunnel/status")
    def tunnel_status(
        config: str | None = None,
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        return tunnel_call(lambda: open_tunnel(config).status())

    @app.post("/api/v1/tunnel/tunnels")
    def tunnel_create(
        payload: dict[str, Any],
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        return tunnel_call(lambda: open_tunnel().create_tunnel(str(payload.get("name") or "")))

    @app.put("/api/v1/tunnel/services/{product_id}/hostname")
    def tunnel_set_hostname(
        product_id: str,
        payload: dict[str, Any],
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        config = str(payload.get("configPath") or "")
        return tunnel_call(
            lambda: open_tunnel(config or None).set_hostname(product_id, str(payload.get("hostname") or ""))
        )

    @app.post("/api/v1/tunnel/services/{product_id}/enable")
    def tunnel_enable(
        product_id: str,
        payload: Optional[dict[str, Any]] = Body(default=None),
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        body = payload or {}
        hostname = body.get("hostname")
        config = str(body.get("configPath") or "")
        return tunnel_call(
            lambda: open_tunnel(config or None).enable(product_id, str(hostname) if hostname else None)
        )

    @app.post("/api/v1/tunnel/services/{product_id}/disable")
    def tunnel_disable(
        product_id: str,
        payload: Optional[dict[str, Any]] = Body(default=None),
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        body = payload or {}
        config = str(body.get("configPath") or "")
        return tunnel_call(lambda: open_tunnel(config or None).disable(product_id))

    @app.post("/api/v1/tunnel/connector/reload")
    def tunnel_reload(
        payload: Optional[dict[str, Any]] = Body(default=None),
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        config = str((payload or {}).get("configPath") or "")
        return tunnel_call(lambda: open_tunnel(config or None).reload_connector())

    @app.post("/api/v1/tunnel/connector/stop")
    def tunnel_stop(
        payload: Optional[dict[str, Any]] = Body(default=None),
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        config = str((payload or {}).get("configPath") or "")
        return tunnel_call(lambda: open_tunnel(config or None).stop_connector())

    @app.post("/api/v1/tunnel/connector/start")
    def tunnel_start(
        payload: Optional[dict[str, Any]] = Body(default=None),
        _: None = Depends(require_admin),
    ) -> dict[str, Any]:
        config = str((payload or {}).get("configPath") or "")
        return tunnel_call(lambda: open_tunnel(config or None).start_connector())

    @app.get("/api/v1/portal/host-status")
    def portal_host_status() -> dict[str, Any]:
        try:
            return {"ok": True, "data": build_host_status()}
        except Exception as exc:
            return JSONResponse(
                status_code=500,
                content={"ok": False, "error": str(exc)},
            )

    @app.get("/")
    async def index_page() -> FileResponse:
        index = static_root / "index.html"
        if not index.is_file():
            raise HTTPException(status_code=404, detail="index.html not found")
        response = FileResponse(index, media_type="text/html; charset=utf-8")
        response.headers["Cache-Control"] = STATIC_NO_CACHE
        response.headers["Pragma"] = "no-cache"
        return response

    app.mount("/", StaticFiles(directory=str(static_root), html=True), name="static")
    return app


def _bootstrap_portal_env() -> None:
    import os
    from pathlib import Path

    from server.env_loader import load_portal_env

    root = Path(os.environ.get("PORTAL_ROOT", Path(__file__).resolve().parents[1]))
    load_portal_env(root)


_bootstrap_portal_env()
app = create_app()
