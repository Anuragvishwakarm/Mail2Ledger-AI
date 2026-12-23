"""L3.1: every setting comes from backend/.env; nothing is built into the code."""

import re
import sys
from pathlib import Path

from django.conf import settings

BACKEND = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(BACKEND))
import check_env  # noqa: E402

SETTINGS = BACKEND / "config" / "settings"


def _names_read_from_env() -> set[str]:
    text = "\n".join(p.read_text(encoding="utf-8") for p in SETTINGS.glob("*.py"))
    return set(re.findall(r'env(?:\.\w+)?\(\s*"([A-Z0-9_]+)"', text)) | set(
        re.findall(r'_folder\(\s*"([A-Z0-9_]+)"', text)
    )


def test_settings_have_no_built_in_values():
    for path in SETTINGS.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "default=" not in text, f"{path.name} has a built-in value"
        assert "setdefault" not in text, f"{path.name} sets a built-in value"


def test_every_setting_is_listed_in_env_example():
    example = check_env.read(BACKEND / ".env.example")
    assert _names_read_from_env() <= set(example)
    assert "BACKEND_URL" in example  # read by the website (frontend/next.config.ts)


def test_tests_use_the_env_file_values():
    env = check_env.read(BACKEND / ".env")
    assert settings.FRONTEND_URL == env["FRONTEND_URL"].rstrip("/")
    assert settings.GOOGLE_CLIENT_ID == env["GOOGLE_CLIENT_ID"]
    assert settings.OCR_ENGINE == env["OCR_ENGINE"]


def test_folders_are_inside_backend_when_relative(monkeypatch):
    from config.settings import base

    monkeypatch.setenv("SOME_FOLDER", "data/x")
    assert base._folder("SOME_FOLDER") == base.BASE_DIR / "data" / "x"
    absolute = str(Path("/srv/files").resolve())
    monkeypatch.setenv("SOME_FOLDER", absolute)
    assert base._folder("SOME_FOLDER") == Path(absolute)


def test_check_env_lists_missing_and_empty(tmp_path):
    example = {"A": "1", "SECRET": "", "JWT_SIGNING_KEY": ""}
    missing, empty = check_env.problems(example, {"SECRET": "", "JWT_SIGNING_KEY": ""})
    assert missing == ["A"] and empty == ["SECRET"]


def test_check_env_add_copies_lines_but_never_secrets(tmp_path):
    env = tmp_path / ".env"
    env.write_text("DATABASE_URL=postgres://me@db/x\n", encoding="utf-8")
    example = {"DATABASE_URL": "x", "OCR_ENGINE": "by-language", "TOKEN_ENCRYPTION_KEYS": ""}
    added = check_env.add_missing(env, example, ["OCR_ENGINE", "TOKEN_ENCRYPTION_KEYS"])
    assert added == ["OCR_ENGINE"]
    values = check_env.read(env)
    assert values["OCR_ENGINE"] == "by-language" and "TOKEN_ENCRYPTION_KEYS" not in values
    assert values["DATABASE_URL"] == "postgres://me@db/x"
    assert (tmp_path / ".env.bak").read_text(encoding="utf-8") == "DATABASE_URL=postgres://me@db/x\n"
