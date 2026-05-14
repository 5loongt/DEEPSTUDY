from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values, load_dotenv, set_key, unset_key


BASE_DIR = Path(__file__).parent
ENV_FILE = BASE_DIR / ".env"
API_KEY_NAME = "DEEPSEEK_API_KEY"
MODEL_NAME = "DEEPSEEK_MODEL"
DEFAULT_MODEL = "deepseek-chat"


@dataclass(frozen=True)
class ApiKeyStatus:
    configured: bool
    masked_key: str
    model: str
    env_file: str
    env_file_exists: bool
    env_file_has_key: bool
    source: str

    def to_dict(self) -> dict[str, str | bool]:
        return {
            "configured": self.configured,
            "masked_key": self.masked_key,
            "model": self.model,
            "env_file": self.env_file,
            "env_file_exists": self.env_file_exists,
            "env_file_has_key": self.env_file_has_key,
            "source": self.source,
        }


def refresh_environment(override: bool = True) -> None:
    load_dotenv(ENV_FILE, override=override)


def mask_secret(secret: str | None) -> str:
    if not secret:
        return "not configured"
    if len(secret) <= 8:
        return "*" * len(secret)
    return f"{secret[:4]}...{secret[-4:]}"


def validate_api_key(api_key: str) -> str:
    value = api_key.strip()
    if not value:
        raise ValueError("API Key cannot be empty.")
    if len(value) < 8:
        raise ValueError("API Key is too short.")
    if re.search(r"\s", value):
        raise ValueError("API Key cannot contain spaces or line breaks.")
    return value


def validate_model(model: str | None) -> str:
    value = (model or DEFAULT_MODEL).strip()
    if not value:
        return DEFAULT_MODEL
    if re.search(r"\s", value):
        raise ValueError("Model name cannot contain spaces or line breaks.")
    return value


def read_env_file() -> dict[str, str]:
    if not ENV_FILE.exists():
        return {}
    return {key: value for key, value in dotenv_values(ENV_FILE).items() if value is not None}


def get_api_key() -> str | None:
    refresh_environment(override=False)
    value = os.getenv(API_KEY_NAME)
    return value.strip() if value else None


def get_model() -> str:
    refresh_environment(override=False)
    return validate_model(os.getenv(MODEL_NAME))


def get_status() -> ApiKeyStatus:
    refresh_environment(override=False)
    values = read_env_file()
    api_key = os.getenv(API_KEY_NAME) or values.get(API_KEY_NAME)
    model = os.getenv(MODEL_NAME) or values.get(MODEL_NAME) or DEFAULT_MODEL
    env_file_has_key = bool(values.get(API_KEY_NAME))
    source = "not configured"
    if os.getenv(API_KEY_NAME):
        source = "environment"
    elif env_file_has_key:
        source = ".env"

    return ApiKeyStatus(
        configured=bool(api_key),
        masked_key=mask_secret(api_key),
        model=validate_model(model),
        env_file=str(ENV_FILE),
        env_file_exists=ENV_FILE.exists(),
        env_file_has_key=env_file_has_key,
        source=source,
    )


def set_api_key(api_key: str, model: str | None = None) -> ApiKeyStatus:
    key_value = validate_api_key(api_key)
    model_value = validate_model(model)
    ENV_FILE.touch(exist_ok=True)
    set_key(ENV_FILE, API_KEY_NAME, key_value, quote_mode="never")
    set_key(ENV_FILE, MODEL_NAME, model_value, quote_mode="never")
    os.environ[API_KEY_NAME] = key_value
    os.environ[MODEL_NAME] = model_value
    refresh_environment(override=True)
    return get_status()


def delete_api_key() -> ApiKeyStatus:
    if ENV_FILE.exists():
        unset_key(ENV_FILE, API_KEY_NAME)
    os.environ.pop(API_KEY_NAME, None)
    refresh_environment(override=True)
    return get_status()


def require_api_key() -> str:
    api_key = get_api_key()
    if not api_key:
        raise RuntimeError(
            "DEEPSEEK_API_KEY is not configured. Use '/apikey set <key>' "
            "or create a .env file with DEEPSEEK_API_KEY=your_key."
        )
    return api_key
