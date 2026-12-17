"""설정: .env(키=값)를 읽고, 같은 이름의 환경변수가 있으면 그쪽이 이긴다."""

import os
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ENV = REPO_ROOT / ".env"


def _read_env(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    values = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            values[k.strip()] = v.strip().strip('"').strip("'")
    return values


def _vendor_kordoc() -> str:
    """저장소에 소스째 들어 있는 kordoc(vendor/kordoc)을 빌드했으면 그 경로. 설정 없이도 쓰이게 한다."""
    cli = REPO_ROOT / "vendor" / "kordoc" / "dist" / "cli.js"
    return str(cli) if cli.is_file() else ""


@dataclass
class Settings:
    llm_base_url: str
    llm_model: str
    llm_api_key: str | None
    llm_timeout: float
    llm_reasoning_effort: str | None = None
    bizinfo_api_key: str = ""
    data_dir: Path = REPO_ROOT / "data"
    kordoc_cli: str = ""
    llm_review_models: list[str] = field(default_factory=list)  # [LLM 분석]·[LLM 검토] 에서 고를 LLM(비면 LLM_MODEL)
    kanana_base_url: str = ""  # 결정모델(카나나) 게이트([검토] 버튼). 비우면 끔
    criteria_llm_base_url: str = ""
    criteria_llm_model: str = ""
    criteria_llm_api_key: str | None = None

    @classmethod
    def load(cls, env_path: Path = DEFAULT_ENV) -> "Settings":
        file_values = _read_env(env_path)

        def get(key: str, default: str = "") -> str:
            return os.environ.get(key) or file_values.get(key) or default

        return cls(
            llm_base_url=get("LLM_BASE_URL", "http://localhost:11434/v1"),
            llm_model=get("LLM_MODEL"),
            llm_api_key=get("LLM_API_KEY") or None,
            llm_timeout=float(get("LLM_TIMEOUT", "120")),
            llm_reasoning_effort=get("LLM_REASONING_EFFORT") or None,
            bizinfo_api_key=get("BIZINFO_API_KEY"),
            data_dir=Path(get("DATA_DIR") or REPO_ROOT / "data"),
            kordoc_cli=get("KORDOC_CLI") or _vendor_kordoc(),
            llm_review_models=[m.strip() for m in get("LLM_REVIEW_MODELS").split(",") if m.strip()]
            or ([get("LLM_MODEL")] if get("LLM_MODEL") else []),
            kanana_base_url=get("KANANA_BASE_URL"),
            criteria_llm_base_url=get("CRITERIA_LLM_BASE_URL"),
            criteria_llm_model=get("CRITERIA_LLM_MODEL"),
            criteria_llm_api_key=get("CRITERIA_LLM_API_KEY") or None,
        )
