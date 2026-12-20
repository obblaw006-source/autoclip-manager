"""Faux serveur TikTok local, pour tester AutoClip sans toucher au vrai TikTok.

Il imite les réponses documentées de l'API officielle (OAuth v2 + Content Posting API).
"""
import socket
import threading
import time

import uvicorn
from fastapi import FastAPI, Form, Header, Request
from fastapi.responses import JSONResponse


def ok(data: dict) -> JSONResponse:
    return JSONResponse({"data": data, "error": {"code": "ok", "message": "", "log_id": "test"}})


def err(code: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"data": {}, "error": {"code": code, "message": code, "log_id": "test"}}, status_code=status)


class FakeTikTok:
    def __init__(self):
        self.reset()
        self.app = self._build()
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        self.port = sock.getsockname()[1]
        sock.close()
        self.base = f"http://127.0.0.1:{self.port}"
        self.server = uvicorn.Server(uvicorn.Config(self.app, port=self.port, log_level="warning"))
        threading.Thread(target=self.server.run, daemon=True).start()
        for _ in range(100):
            if self.server.started:
                break
            time.sleep(0.05)

    def reset(self):
        self.calls: list[str] = []
        self.token_n = 0
        self.valid_tokens: set[str] = set()
        self.inits: list[dict] = []
        self.uploads: dict[str, int] = {}
        self.init_error: str | None = None
        self.drop_init_response = False
        self.final_status = "PUBLISH_COMPLETE"
        self.revoked: list[str] = []
        self.privacy_options = ["SELF_ONLY"]

    def stop(self):
        self.server.should_exit = True

    def _auth(self, authorization: str | None) -> bool:
        return bool(authorization) and authorization.removeprefix("Bearer ") in self.valid_tokens

    def _build(self) -> FastAPI:
        app, me = FastAPI(), self

        @app.post("/v2/oauth/token/")
        def token(client_key: str = Form(), client_secret: str = Form(), grant_type: str = Form(),
                  code: str | None = Form(None), refresh_token: str | None = Form(None)):
            me.calls.append(f"token:{grant_type}")
            if client_secret != "secret-test":
                return JSONResponse({"error": "invalid_client", "error_description": "bad secret"}, 401)
            if grant_type == "authorization_code" and code != "code-ok":
                return JSONResponse({"error": "invalid_grant", "error_description": "bad code"}, 400)
            me.token_n += 1
            tok = f"act.{me.token_n}"
            me.valid_tokens.add(tok)
            return {"access_token": tok, "refresh_token": f"rft.{me.token_n}", "expires_in": 86400,
                    "refresh_expires_in": 31536000, "open_id": "open-123456789",
                    "scope": "user.info.basic,video.publish,video.upload", "token_type": "Bearer"}

        @app.post("/v2/oauth/revoke/")
        def revoke(token: str = Form()):
            me.revoked.append(token)
            return {}

        @app.get("/v2/user/info/")
        def user_info(authorization: str = Header(None)):
            if not me._auth(authorization):
                return err("access_token_invalid", 401)
            return ok({"user": {"open_id": "open-123456789", "display_name": "Nathan Test",
                                "username": "nathan_test", "avatar_url": "https://example.invalid/a.jpg"}})

        @app.post("/v2/post/publish/creator_info/query/")
        def creator(authorization: str = Header(None)):
            me.calls.append("creator_info")
            if not me._auth(authorization):
                return err("access_token_invalid", 401)
            return ok({"creator_avatar_url": "", "creator_username": "nathan_test",
                       "creator_nickname": "Nathan Test", "privacy_level_options": me.privacy_options,
                       "comment_disabled": False, "duet_disabled": False, "stitch_disabled": True,
                       "max_video_post_duration_sec": 600})

        async def _init(request: Request, authorization: str | None, kind: str):
            me.calls.append(f"init:{kind}")
            if not me._auth(authorization):
                return err("access_token_invalid", 401)
            if me.init_error:
                return err(me.init_error, 429 if "rate" in me.init_error else 403)
            body = await request.json()
            pid = f"v_pub_file~v2-1.{len(me.inits) + 1}"
            me.inits.append({"kind": kind, "publish_id": pid, **body})
            if me.drop_init_response:
                # TikTok a créé la publication mais la réponse se perd (coupure réseau)
                raise RuntimeError("connexion coupée")
            return ok({"publish_id": pid, "upload_url": f"{me.base}/upload/{pid}"})

        @app.post("/v2/post/publish/video/init/")
        async def init_direct(request: Request, authorization: str = Header(None)):
            return await _init(request, authorization, "direct")

        @app.post("/v2/post/publish/inbox/video/init/")
        async def init_inbox(request: Request, authorization: str = Header(None)):
            return await _init(request, authorization, "inbox")

        @app.put("/upload/{pid}")
        async def upload(pid: str, request: Request, content_range: str = Header()):
            data = await request.body()
            start_end, total = content_range.removeprefix("bytes ").split("/")
            start, end = (int(x) for x in start_end.split("-"))
            assert end - start + 1 == len(data)
            me.uploads[pid] = me.uploads.get(pid, 0) + len(data)
            return JSONResponse({}, status_code=201 if me.uploads[pid] == int(total) else 206)

        @app.post("/v2/post/publish/status/fetch/")
        async def status(request: Request, authorization: str = Header(None)):
            if not me._auth(authorization):
                return err("access_token_invalid", 401)
            pid = (await request.json())["publish_id"]
            init = next(i for i in me.inits if i["publish_id"] == pid)
            size = init["source_info"]["video_size"]
            if me.uploads.get(pid, 0) < size:
                return ok({"status": "PROCESSING_UPLOAD", "uploaded_bytes": me.uploads.get(pid, 0)})
            if me.final_status == "FAILED":
                return ok({"status": "FAILED", "fail_reason": "file_format_check_failed"})
            if init["kind"] == "inbox":
                return ok({"status": "SEND_TO_USER_INBOX"})
            return ok({"status": me.final_status, "publicaly_available_post_id": [7300000000000000001]})

        return app
