import json
from pathlib import Path


def read_json_file(path) -> object:
    """Read and parse a UTF-8 JSON file."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {file_path}")
    if not file_path.is_file():
        raise ValueError(f"Configuration path is not a file: {file_path}")

    with file_path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json_atomic(path, data, *, indent: int = 4, allow_nan: bool = True) -> Path:
    """Write JSON data atomically via a temporary file in the same directory."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = file_path.with_name(f"{file_path.name}.tmp")

    try:
        with temporary_path.open("w", encoding="utf-8") as handle:
            json.dump(
                data,
                handle,
                indent=indent,
                ensure_ascii=False,
                allow_nan=allow_nan,
            )
            handle.flush()
        temporary_path.replace(file_path)
    except Exception:
        if temporary_path.exists():
            temporary_path.unlink()
        raise

    return file_path
