import sys
from pathlib import Path


class AppPaths:
    """Centralized path resolution for source and frozen builds."""

    @staticmethod
    def application_root() -> Path:
        if getattr(sys, "frozen", False):
            return Path(sys.executable).resolve().parent
        return Path(__file__).resolve().parents[2]

    @staticmethod
    def config_dir() -> Path:
        return AppPaths.application_root() / "config"

    @staticmethod
    def data_dir() -> Path:
        return AppPaths.application_root() / "data"

    @staticmethod
    def logs_dir() -> Path:
        return AppPaths.application_root() / "logs"

    @staticmethod
    def assets_dir() -> Path:
        return AppPaths.application_root() / "assets"

    @staticmethod
    def icons_dir() -> Path:
        return AppPaths.assets_dir() / "icons"

    @staticmethod
    def resolve_app_path(relative_path: str, label: str = "Path") -> Path:
        """Resolve a relative path safely inside the application root."""
        if not isinstance(relative_path, str) or not relative_path.strip():
            raise ValueError(f"{label} is required.")

        candidate = Path(relative_path)
        if candidate.is_absolute():
            raise ValueError(f"Absolute {label.lower()}s are not allowed.")

        root = AppPaths.application_root().resolve()
        resolved = (root / candidate).resolve()
        if not resolved.is_relative_to(root):
            raise ValueError(
                f"{label} cannot escape the application directory."
            )
        return resolved
