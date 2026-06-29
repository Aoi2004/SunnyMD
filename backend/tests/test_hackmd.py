import asyncio
import json

import httpx

import app.hackmd as hackmd_module


def test_create_hackmd_note_sends_bearer_token_private_permissions_and_tags(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["authorization"] = request.headers.get("Authorization")
        captured["payload"] = json.loads(request.content)
        return httpx.Response(201, json={"id": "internal-id", "shortId": "short-note-id"})

    original_client = httpx.AsyncClient
    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(
        hackmd_module.httpx,
        "AsyncClient",
        lambda **kwargs: original_client(transport=transport, **kwargs),
    )

    url = asyncio.run(
        hackmd_module.create_hackmd_note("secret-token", "題名", "# 本文", ["one", "two"])
    )

    assert url == "https://hackmd.io/short-note-id"
    assert captured == {
        "url": "https://api.hackmd.io/v1/notes",
        "authorization": "Bearer secret-token",
        "payload": {
            "title": "題名",
            "content": "# 本文",
            "tags": ["one", "two"],
            "readPermission": "owner",
            "writePermission": "owner",
            "commentPermission": "disabled",
        },
    }


def test_create_hackmd_note_does_not_relay_remote_error_body(monkeypatch) -> None:
    original_client = httpx.AsyncClient
    transport = httpx.MockTransport(
        lambda request: httpx.Response(500, text="remote-secret-debug-details")
    )
    monkeypatch.setattr(
        hackmd_module.httpx,
        "AsyncClient",
        lambda **kwargs: original_client(transport=transport, **kwargs),
    )

    try:
        asyncio.run(hackmd_module.create_hackmd_note("secret-token", "題名", "本文", []))
    except hackmd_module.HackMDError as exc:
        assert "remote-secret-debug-details" not in str(exc)
        assert "secret-token" not in str(exc)
    else:
        raise AssertionError("HackMDError was not raised")
