from __future__ import annotations

import logging
import os
from pathlib import Path
from urllib.parse import urlparse

from .config import settings
from .schemas import ConvertOptions

logger = logging.getLogger(__name__)


class ConversionConfigurationError(ValueError):
    """ブラウザへ返しても秘密情報を含まない設定エラー。"""


def validate_azure_endpoint(endpoint: str | None, label: str) -> None:
    if not endpoint:
        return
    parsed = urlparse(endpoint)
    hostname = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not hostname:
        raise ConversionConfigurationError(f"{label}はHTTPSのAzure endpointを指定してください。")
    if parsed.username or parsed.password or parsed.port not in (None, 443):
        raise ConversionConfigurationError(f"{label}に認証情報や独自ポートは指定できません。")
    if parsed.query or parsed.fragment:
        raise ConversionConfigurationError(f"{label}にqueryやfragmentは指定できません。")
    if not any(hostname.endswith(suffix.lower()) for suffix in settings.allowed_azure_suffixes):
        raise ConversionConfigurationError(f"{label}は許可されたAzureドメインではありません。")


def build_converter(options: ConvertOptions):
    from markitdown import MarkItDown

    if options.enable_plugins and not settings.enable_plugins:
        raise ConversionConfigurationError("プラグインはサーバー設定で無効です。")
    if options.use_llm and not settings.enable_llm:
        raise ConversionConfigurationError("LLM連携はサーバー設定で無効です。")
    if (options.use_docintel or options.use_cu) and not settings.enable_azure:
        raise ConversionConfigurationError("Azure連携はサーバー設定で無効です。")

    docintel_endpoint = settings.docintel_endpoint if options.use_docintel else None
    cu_endpoint = settings.cu_endpoint if options.use_cu else None
    if options.use_docintel and not docintel_endpoint:
        raise ConversionConfigurationError("Document Intelligence endpointがサーバーに設定されていません。")
    if options.use_cu and not cu_endpoint:
        raise ConversionConfigurationError("Content Understanding endpointがサーバーに設定されていません。")
    validate_azure_endpoint(docintel_endpoint, "Document Intelligence endpoint")
    validate_azure_endpoint(cu_endpoint, "Content Understanding endpoint")

    kwargs: dict[str, object] = {"enable_plugins": options.enable_plugins}
    if options.use_llm:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ConversionConfigurationError("LLMを利用するには、サーバーのAPIキー設定が必要です。")
        from openai import OpenAI

        kwargs.update(
            llm_client=OpenAI(api_key=api_key),
            llm_model=options.llm_model,
        )
        if options.llm_prompt:
            kwargs["llm_prompt"] = options.llm_prompt
    if docintel_endpoint:
        kwargs["docintel_endpoint"] = docintel_endpoint
    if cu_endpoint:
        kwargs["cu_endpoint"] = cu_endpoint
    if options.cu_analyzer_id:
        if not cu_endpoint:
            raise ConversionConfigurationError("analyzer idを使う場合はContent Understandingも有効にしてください。")
        kwargs["cu_analyzer_id"] = options.cu_analyzer_id

    return MarkItDown(**kwargs)


def convert_local_file(path: Path, options: ConvertOptions) -> tuple[str, list[str]]:
    converter = build_converter(options)
    # convert_local()だけを使い、URLやネットワーク上の任意リソースを入力として扱わせません。
    result = converter.convert_local(path)
    markdown = getattr(result, "text_content", None) or getattr(result, "markdown", None)
    if markdown is None:
        raise RuntimeError("MarkItDownから変換結果を取得できませんでした。")

    warnings: list[str] = []
    raw_warnings = getattr(result, "warnings", None)
    if raw_warnings:
        # ライブラリ由来の文面には一時パス等が含まれ得るため、そのままAPIへ返さない。
        logger.warning("MarkItDown returned warning(s)")
        warnings.append("変換ライブラリから警告がありました。出力内容を確認してください。")
    if options.enable_plugins:
        warnings.append("プラグインを有効にしました。利用できる機能はサーバーに導入済みのプラグインに依存します。")
    return str(markdown), warnings
