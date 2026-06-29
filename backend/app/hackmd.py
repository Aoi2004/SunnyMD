from __future__ import annotations

import re

import httpx

HACKMD_NOTES_URL = "https://api.hackmd.io/v1/notes"
SAFE_NOTE_ID = re.compile(r"^[A-Za-z0-9_-]+$")


class HackMDError(Exception):
    """HackMDとの通信失敗。詳細やトークンをクライアントへ出さない。"""


async def create_hackmd_note(token: str, title: str, markdown: str, tags: list[str]) -> str:
    payload = {
        "title": title,
        "content": markdown,
        "tags": tags,
        "readPermission": "owner",
        "writePermission": "owner",
        "commentPermission": "disabled",
    }
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.post(
                HACKMD_NOTES_URL,
                headers={"Authorization": f"Bearer {token}"},
                json=payload,
            )
    except httpx.TimeoutException as exc:
        raise HackMDError("HackMDへの接続がタイムアウトしました。しばらくしてから再試行してください。") from exc
    except httpx.HTTPError as exc:
        raise HackMDError("HackMDへ接続できませんでした。ネットワーク接続を確認してください。") from exc

    if response.status_code == 401:
        raise HackMDError("HackMD APIトークンが無効です。サーバーの設定を確認してください。")
    if response.status_code == 403:
        raise HackMDError("HackMDでノートを作成する権限がありません。")
    if response.status_code == 429:
        raise HackMDError("HackMD APIの利用上限に達しました。しばらくしてから再試行してください。")
    if response.status_code not in {200, 201}:
        raise HackMDError("HackMDでノートを作成できませんでした。入力内容を確認して再試行してください。")

    try:
        body = response.json()
    except ValueError as exc:
        raise HackMDError("HackMDから正しい応答を受け取れませんでした。") from exc

    note_id = body.get("shortId") or body.get("id")
    if not isinstance(note_id, str) or not SAFE_NOTE_ID.fullmatch(note_id):
        raise HackMDError("HackMDのノートURLを取得できませんでした。")
    return f"https://hackmd.io/{note_id}"
