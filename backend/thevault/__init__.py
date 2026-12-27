"""The Vault. Its version is the installed package's (backend/pyproject.toml),
so the number lives in one place."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("thevault")
except PackageNotFoundError:  # run from a source folder that was never installed
    __version__ = "0.0.0"
