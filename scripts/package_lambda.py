"""Assemble the CloudPhoenix Lambda source and its Python dependencies."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BUILD_DIR = PROJECT_ROOT / "terraform" / "lambda" / "build"


def build_package(config_path: Path) -> Path:
    config_path = config_path.resolve()
    if not config_path.is_file():
        raise FileNotFoundError(f"Config file does not exist: {config_path}")

    if BUILD_DIR.parent != PROJECT_ROOT / "terraform" / "lambda":
        raise RuntimeError("Refusing to build outside terraform/lambda.")
    # Keep the generated directory itself in place; some synced Windows
    # workspaces protect directory deletion while still allowing file writes.
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            "--upgrade",
            "--platform",
            "manylinux2014_x86_64",
            "--implementation",
            "cp",
            "--python-version",
            "311",
            "--only-binary=:all:",
            "--target",
            str(BUILD_DIR),
            "-r",
            str(PROJECT_ROOT / "requirements.txt"),
        ],
        check=True,
    )
    shutil.copytree(
        PROJECT_ROOT / "monitor",
        BUILD_DIR / "monitor",
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("test_*.py", "__pycache__", "*.pyc"),
    )
    config_dir = BUILD_DIR / "config"
    config_dir.mkdir(exist_ok=True)
    shutil.copy2(config_path, config_dir / "monitor-config.yaml")

    archive_path = PROJECT_ROOT / "terraform" / "lambda" / "function.zip"
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for file_path in BUILD_DIR.rglob("*"):
            if file_path.is_file() and "__pycache__" not in file_path.parts and file_path.suffix != ".pyc":
                archive.write(file_path, file_path.relative_to(BUILD_DIR))
    return BUILD_DIR


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=PROJECT_ROOT / "config" / "monitor-config.yaml",
        help="Monitor config to include in the Lambda package.",
    )
    args = parser.parse_args()
    package_dir = build_package(args.config)
    print(f"Lambda package created from {package_dir}")


if __name__ == "__main__":
    main()
