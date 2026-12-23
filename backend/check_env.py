"""Check backend/.env against backend/.env.example.

    python check_env.py         list names missing from .env, or empty where a value is needed
    python check_env.py --add   also copy the missing lines from .env.example into .env
                                (keeps a copy of your old file as .env.bak; never copies secrets)

Prints names only, never values. Uses only Python itself (works before pip install).
"""

import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Names that may be left empty (see the notes in .env.example).
MAY_BE_EMPTY = {
    "JWT_SIGNING_KEY",
    "EMAIL_HOST",
    "EMAIL_HOST_USER",
    "EMAIL_HOST_PASSWORD",
    "REDIS_URL",
}

# Your own secrets and database login: never copied from the example, you must type them.
NEVER_COPY = {"DJANGO_SECRET_KEY", "DATABASE_URL", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "TOKEN_ENCRYPTION_KEYS"}


def read(path: Path) -> dict[str, str]:
    values = {}
    for line in path.read_text(encoding="utf-8-sig", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip("'\"")
    return values


def problems(example: dict[str, str], env: dict[str, str]) -> tuple[list[str], list[str]]:
    missing = [k for k in example if k not in env]
    empty = [k for k in example if k in env and not env[k] and k not in MAY_BE_EMPTY]
    return missing, empty


def add_missing(env_path: Path, example: dict[str, str], missing: list[str]) -> list[str]:
    """Append the example lines for missing names (not secrets). Returns the names added."""
    to_add = [k for k in missing if k not in NEVER_COPY]
    if to_add:
        shutil.copyfile(env_path, env_path.with_name(".env.bak"))
        text = env_path.read_text(encoding="utf-8-sig", errors="ignore")
        lines = [f"{k}={example[k]}" for k in to_add]
        sep = "" if text.endswith("\n") or not text else "\n"
        added = "\n# Added by check_env.py from .env.example\n" + "\n".join(lines) + "\n"
        env_path.write_text(text + sep + added, "utf-8")
    return to_add


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    env_path, example_path = HERE / ".env", HERE / ".env.example"
    if not env_path.exists():
        print("backend\\.env not found. Copy .env.example to .env and fill it in.")
        return 1
    example = read(example_path)
    missing, empty = problems(example, read(env_path))
    if "--add" in argv and missing:
        added = add_missing(env_path, example, missing)
        if added:
            print(f"Added {len(added)} lines to backend\\.env (old file saved as .env.bak):")
            for k in added:
                print("   ", k)
        missing, empty = problems(example, read(env_path))
    if missing:
        print("Add these lines to backend\\.env (copy them from .env.example):")
        for k in missing:
            print("   ", k)
    if empty:
        print("These lines in backend\\.env need a value:")
        for k in empty:
            print("   ", k)
    if missing or empty:
        return 1
    print(".env OK: every setting is there.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
