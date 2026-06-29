from __future__ import annotations

import json
import logging
import re
import tempfile
import time
import unicodedata
import uuid
from importlib.metadata import entry_points
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError

from .config import settings
from .converter import ConversionConfigurationError, convert_local_file
from .hackmd import HackMDError, create_hackmd_note
from .schemas import (
    ConvertOptions,
    ConvertResponse,
    HackMDCreateNoteRequest,
    HackMDCreateNoteResponse,
    HealthResponse,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {
    ".pdf", ".docx", ".pptx", ".xlsx", ".xls", ".csv", ".json", ".xml",
    ".html", ".htm", ".txt", ".md", ".zip", ".epub", ".png", ".jpg",
    ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp",
}
CHUNK_SIZE = 1024 * 1024
MAX_ORIGINAL_FILENAME_LENGTH = 255

app = FastAPI(title="SunnyMD API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.allowed_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


def safe_output_filename(requested: str | None, original: str) -> str:
    candidate = requested or f"{Path(original).stem}.md"
    candidate = Path(candidate).name
    if not candidate.lower().endswith(".md"):
        candidate += ".md"
    candidate = re.sub(r"[^\w.()\- ]", "_", candidate, flags=re.UNICODE).strip(" .")
    candidate = candidate or "converted.md"
    if candidate.split(".", 1)[0].upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}:
        candidate = f"_{candidate}"
    return candidate[:197] + ".md" if len(candidate) > 200 else candidate


def safe_original_filename(raw: str | None) -> str:
    # POSIX/Windows両方の区切りを除去し、ログやレスポンスへ制御文字を出さない。
    name = (raw or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join("_" if unicodedata.category(char).startswith("C") else char for char in name)
    name = name.strip(" .")
    if len(name) > MAX_ORIGINAL_FILENAME_LENGTH:
        suffix = Path(name).suffix[-20:]
        name = name[: MAX_ORIGINAL_FILENAME_LENGTH - len(suffix)] + suffix
    return name


def parse_options(raw: str) -> ConvertOptions:
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError
        return ConvertOptions.model_validate(data)
    except (json.JSONDecodeError, ValidationError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="変換オプションの形式が正しくありません。") from exc


async def save_upload(upload: UploadFile, destination: Path) -> None:
    total = 0
    with destination.open("xb") as output:
        while chunk := await upload.read(CHUNK_SIZE):
            total += len(chunk)
            if total > settings.max_file_size_bytes:
                raise HTTPException(
                    status_code=413,
                    detail=f"ファイルサイズは{settings.max_file_size_mb}MB以下にしてください。",
                )
            output.write(chunk)
    if total == 0:
        raise HTTPException(status_code=400, detail="空のファイルは変換できません。")


@app.get("/api/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    try:
        import markitdown  # noqa: F401

        available = True
    except ImportError:
        available = False
    return HealthResponse(
        status="ok" if available else "degraded",
        markitdown_available=available,
        max_file_size_mb=settings.max_file_size_mb,
        plugins_enabled=settings.enable_plugins,
        plugin_count=len(entry_points(group="markitdown.plugin")),
        llm_configured=settings.llm_configured,
        azure_configured=settings.azure_configured,
        hackmd_configured=settings.hackmd_configured,
    )


@app.post("/api/convert", response_model=ConvertResponse)
async def convert(file: UploadFile = File(...), options: str = Form("{}")) -> ConvertResponse:
    original_name = safe_original_filename(file.filename)
    extension = Path(original_name).suffix.lower()
    if not original_name or extension not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise HTTPException(status_code=415, detail=f"対応していないファイル形式です。対応形式: {allowed}")

    parsed_options = parse_options(options)
    started = time.perf_counter()
    try:
        with tempfile.TemporaryDirectory(prefix="sunnymd-", dir=settings.temp_dir) as temp:
            temp_root = Path(temp).resolve()
            temp_path = (temp_root / f"{uuid.uuid4().hex}{extension}").resolve()
            if temp_path.parent != temp_root:
                raise HTTPException(status_code=400, detail="ファイル名を安全に処理できませんでした。")
            await save_upload(file, temp_path)
            markdown, warnings = await run_in_threadpool(convert_local_file, temp_path, parsed_options)
    except HTTPException:
        raise
    except ConversionConfigurationError as exc:
        logger.warning("Conversion configuration error for %s", original_name)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Conversion failed for %s", original_name)
        raise HTTPException(
            status_code=500,
            detail="変換に失敗しました。ファイル形式、破損の有無、サーバー設定を確認してください。",
        ) from exc
    finally:
        await file.close()

    return ConvertResponse(
        markdown=markdown,
        original_filename=original_name,
        output_filename=safe_output_filename(parsed_options.output_filename, original_name),
        elapsed_seconds=round(time.perf_counter() - started, 3),
        warnings=warnings,
    )


@app.post("/api/hackmd/create-note", response_model=HackMDCreateNoteResponse)
async def hackmd_create_note(request: HackMDCreateNoteRequest) -> HackMDCreateNoteResponse:
    token = settings.hackmd_api_token
    if not token:
        raise HTTPException(
            status_code=503,
            detail="HackMD連携が設定されていません。サーバーの.envを確認してください。",
        )
    try:
        note_url = await create_hackmd_note(token, request.title, request.markdown, request.tags)
    except HackMDError as exc:
        logger.warning("HackMD note creation failed: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Unexpected HackMD note creation failure")
        raise HTTPException(
            status_code=502,
            detail="HackMD連携で予期しないエラーが発生しました。しばらくしてから再試行してください。",
        ) from exc
    return HackMDCreateNoteResponse(note_url=note_url)
