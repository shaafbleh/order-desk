"""Shared helper: an in-process client that prints each request and its answer."""
import json
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
from orderdesk import make_app  # noqa: E402


class Session:
    def __init__(self, build):
        self.app = make_app(":memory:", build=build)
        self.http = httpx.Client(transport=httpx.WSGITransport(app=self.app), base_url="http://orderdesk.test")

    def call(self, method, path, body=None, headers=None, raw=None, show=True, quiet_body=False):
        kwargs = {"headers": headers or {}}
        if raw is not None:
            kwargs["content"] = raw
        elif body is not None:
            kwargs["json"] = body
        res = self.http.request(method, path, **kwargs)
        if show:
            extra = "".join(f" [{k}: {v}]" for k, v in (headers or {}).items())
            sent = f" {raw!r}" if raw is not None else (
                f" {json.dumps(body, ensure_ascii=False)}" if body is not None else "")
            if len(sent) > 240:
                sent = sent[:200] + f" ... ({len(sent)} characters in all)"
            print(f"> {method} {path}{extra}{sent}")
            if res.headers["content-type"].startswith("application/json"):
                text = json.dumps(res.json(), ensure_ascii=False)
            else:
                text = f"({res.headers['content-type']}, {len(res.content)} bytes)"
            print(f"< {res.status_code} {'' if quiet_body else text}".rstrip())
        return res
