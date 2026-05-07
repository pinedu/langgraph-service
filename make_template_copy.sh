#!/usr/bin/env bash

set -euo pipefail

if [[ $# -lt 2 ]]; then
  echo "Usage: ./make_template_copy.sh <target_dir_name> <python_package_name>"
  echo "Example: ./make_template_copy.sh my_new_service my_new_service"
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_DIR_NAME="$1"
PYTHON_PACKAGE_NAME="$2"
TARGET_DIR="${SCRIPT_DIR}/../${TARGET_DIR_NAME}"
SOURCE_DIR="${SCRIPT_DIR}"
SOURCE_PACKAGE_DIR="${SOURCE_DIR}/langgraph_service_template"

if [[ -e "${TARGET_DIR}" ]]; then
  echo "Target already exists: ${TARGET_DIR}"
  exit 1
fi

echo "Creating new project from template..."
cp -R "${SOURCE_DIR}" "${TARGET_DIR}"

find "${TARGET_DIR}" -name ".DS_Store" -delete
find "${TARGET_DIR}" -name "__pycache__" -type d -prune -exec rm -rf {} +
find "${TARGET_DIR}" -name "*.pyc" -delete

mv "${TARGET_DIR}/langgraph_service_template" "${TARGET_DIR}/${PYTHON_PACKAGE_NAME}"

python3 - <<PY
from pathlib import Path

target_dir = Path(${TARGET_DIR@Q})
package_name = ${PYTHON_PACKAGE_NAME@Q}
target_dir_name = ${TARGET_DIR_NAME@Q}

replacements = {
    "langgraph-service-template": target_dir_name.replace("_", "-"),
    "langgraph_service_template": package_name,
    "LangGraph Service Template": target_dir_name.replace("_", " ").title(),
    "cd scaffold/langgraph_service": f"cd {target_dir_name}",
}

for path in target_dir.rglob("*"):
    if not path.is_file():
        continue
    if path.suffix in {".py", ".toml", ".md", ".txt", ".example", ".sql", ".gitignore"} or path.name in {".env.example", "LICENSE"}:
        try:
            content = path.read_text(encoding="utf-8")
        except Exception:
            continue
        updated = content
        for old, new in replacements.items():
            updated = updated.replace(old, new)
        if updated != content:
            path.write_text(updated, encoding="utf-8")
PY

echo "Done."
echo "New project directory: ${TARGET_DIR}"
echo "Python package name: ${PYTHON_PACKAGE_NAME}"
echo
echo "Next steps:"
echo "  cd ${TARGET_DIR}"
echo "  python3 -m pip install -e '.[dev]'"
echo "  cp .env.example .env"
echo "  pytest -q tests/test_smoke.py"
