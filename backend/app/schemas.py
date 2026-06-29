from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ConvertOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enable_plugins: bool = False
    use_llm: bool = False
    use_docintel: bool = False
    use_cu: bool = False
    llm_model: str = Field(default="gpt-4o", max_length=100)
    llm_prompt: str | None = Field(default=None, max_length=4000)
    cu_analyzer_id: str | None = Field(default=None, max_length=200)
    output_filename: str | None = Field(default=None, max_length=200)

    @field_validator("llm_prompt", "cu_analyzer_id", "output_filename")
    @classmethod
    def empty_to_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @field_validator("llm_model")
    @classmethod
    def validate_model(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("LLMモデル名を入力してください")
        return value


class ConvertResponse(BaseModel):
    markdown: str
    original_filename: str
    output_filename: str
    elapsed_seconds: float
    warnings: list[str]


class HealthResponse(BaseModel):
    status: str
    markitdown_available: bool
    max_file_size_mb: int
    plugins_enabled: bool
    plugin_count: int
    llm_configured: bool
    azure_configured: bool
    hackmd_configured: bool


class HackMDCreateNoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=250)
    markdown: str = Field(min_length=1, max_length=2_000_000)
    tags: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("空文字は指定できません")
        if "\n" in value or "\r" in value:
            raise ValueError("タイトルは1行で入力してください")
        return value.strip()

    @field_validator("markdown")
    @classmethod
    def validate_markdown(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("空文字は指定できません")
        return value

    @field_validator("tags", mode="before")
    @classmethod
    def parse_tags(cls, value: object) -> object:
        if isinstance(value, str):
            return value.split(",")
        return value

    @field_validator("tags")
    @classmethod
    def normalize_tags(cls, tags: list[str]) -> list[str]:
        normalized: list[str] = []
        for raw in tags:
            tag = raw.strip()
            if not tag:
                continue
            if len(tag) > 50:
                raise ValueError("タグは50文字以内にしてください")
            if tag not in normalized:
                normalized.append(tag)
        return normalized


class HackMDCreateNoteResponse(BaseModel):
    note_url: str
