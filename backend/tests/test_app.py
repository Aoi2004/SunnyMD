from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

import app.main as main_module
from app.converter import ConversionConfigurationError, convert_local_file, validate_azure_endpoint
from app.main import app, parse_options, safe_original_filename, safe_output_filename
from app.schemas import ConvertOptions

client = TestClient(app)


def test_health() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert "markitdown_available" in body
    assert body["plugins_enabled"] is False
    assert isinstance(body["plugin_count"], int)
    assert body["llm_configured"] is False
    assert body["azure_configured"] is False
    assert body["hackmd_configured"] is False


def test_output_filename_is_sanitized() -> None:
    assert safe_output_filename("../../report", "input.pdf") == "report.md"
    assert safe_output_filename("CON", "input.pdf") == "_CON.md"


def test_original_filename_removes_paths_controls_and_limits_length() -> None:
    assert safe_original_filename("C:\\secret\\bad\nname.pdf") == "bad_name.pdf"
    assert safe_original_filename("safe\u202ename.pdf") == "safe_name.pdf"
    assert len(safe_original_filename("a" * 300 + ".pdf")) == 255
    assert safe_original_filename("a" * 300 + ".pdf").endswith(".pdf")


def test_default_options_are_local() -> None:
    options = parse_options("{}")
    assert options.enable_plugins is False
    assert options.use_llm is False
    assert options.use_docintel is False
    assert options.use_cu is False


def test_url_or_endpoint_options_are_not_accepted() -> None:
    for raw in ('{"url":"https://example.com/a.pdf"}', '{"docintel_endpoint":"https://example.com"}'):
        response = client.post(
            "/api/convert",
            files={"file": ("input.txt", b"hello", "text/plain")},
            data={"options": raw},
        )
        assert response.status_code == 422


def test_rejects_unsupported_extension() -> None:
    response = client.post(
        "/api/convert",
        files={"file": ("payload.exe", b"not executable", "application/octet-stream")},
        data={"options": "{}"},
    )
    assert response.status_code == 415


def test_rejects_oversized_file_and_removes_temp_file(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(
        main_module,
        "settings",
        SimpleNamespace(max_file_size_bytes=3, max_file_size_mb=0, temp_dir=tmp_path),
    )
    response = client.post(
        "/api/convert",
        files={"file": ("large.txt", b"1234", "text/plain")},
        data={"options": "{}"},
    )
    assert response.status_code == 413
    assert list(tmp_path.iterdir()) == []


def test_temp_file_is_removed_after_conversion(monkeypatch, tmp_path: Path) -> None:
    seen_path: Path | None = None

    def fake_convert(path: Path, options: ConvertOptions) -> tuple[str, list[str]]:
        nonlocal seen_path
        seen_path = path
        assert path.exists()
        assert path.name != "private.txt"
        return "converted", []

    monkeypatch.setattr(main_module, "convert_local_file", fake_convert)
    monkeypatch.setattr(
        main_module,
        "settings",
        SimpleNamespace(max_file_size_bytes=100, max_file_size_mb=1, temp_dir=tmp_path),
    )
    response = client.post(
        "/api/convert",
        files={"file": ("C:\\Users\\me\\private.txt", b"hello", "text/plain")},
        data={"options": "{}"},
    )
    assert response.status_code == 200
    assert response.json()["original_filename"] == "private.txt"
    assert seen_path is not None and not seen_path.exists()
    assert list(tmp_path.iterdir()) == []


def test_library_warning_does_not_leak_local_path(monkeypatch) -> None:
    class FakeConverter:
        def convert_local(self, path: Path):
            return SimpleNamespace(text_content="ok", warnings=[f"failed at {path}"])

    monkeypatch.setattr("app.converter.build_converter", lambda options: FakeConverter())
    markdown, warnings = convert_local_file(Path("C:/secret/temp/file.pdf"), ConvertOptions())
    assert markdown == "ok"
    assert warnings == ["変換ライブラリから警告がありました。出力内容を確認してください。"]
    assert "secret" not in warnings[0]


def test_azure_endpoint_rejects_external_hosts_and_credentials() -> None:
    for endpoint in (
        "http://account.cognitiveservices.azure.com",
        "https://user:pass@account.cognitiveservices.azure.com",
        "https://evil.example.com",
        "https://account.cognitiveservices.azure.com?redirect=https://evil.example.com",
    ):
        try:
            validate_azure_endpoint(endpoint, "endpoint")
        except ConversionConfigurationError:
            pass
        else:
            raise AssertionError(f"unsafe endpoint accepted: {endpoint}")


def test_hackmd_create_note_uses_server_token_and_returns_only_url(monkeypatch) -> None:
    captured: dict[str, object] = {}

    async def fake_create(token: str, title: str, markdown: str, tags: list[str]) -> str:
        captured.update(token=token, title=title, markdown=markdown, tags=tags)
        return "https://hackmd.io/safe-note-id"

    monkeypatch.setattr(main_module, "settings", SimpleNamespace(hackmd_api_token="server-secret"))
    monkeypatch.setattr(main_module, "create_hackmd_note", fake_create)
    response = client.post(
        "/api/hackmd/create-note",
        json={"title": "テスト", "markdown": "# 本文", "tags": "one, two,one"},
    )

    assert response.status_code == 200
    assert response.json() == {"note_url": "https://hackmd.io/safe-note-id"}
    assert captured == {
        "token": "server-secret",
        "title": "テスト",
        "markdown": "# 本文",
        "tags": ["one", "two"],
    }
    assert "server-secret" not in response.text


def test_hackmd_create_note_requires_server_configuration(monkeypatch) -> None:
    monkeypatch.setattr(main_module, "settings", SimpleNamespace(hackmd_api_token=None))
    response = client.post(
        "/api/hackmd/create-note",
        json={"title": "テスト", "markdown": "# 本文", "tags": []},
    )
    assert response.status_code == 503
    assert "トークン" not in response.text


def test_hackmd_create_note_rejects_unexpected_fields(monkeypatch) -> None:
    monkeypatch.setattr(main_module, "settings", SimpleNamespace(hackmd_api_token="server-secret"))
    response = client.post(
        "/api/hackmd/create-note",
        json={"title": "テスト", "markdown": "# 本文", "tags": [], "api_token": "leak"},
    )
    assert response.status_code == 422
