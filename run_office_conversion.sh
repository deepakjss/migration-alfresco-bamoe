#!/usr/bin/env bash
set -euo pipefail

# One-click Alfresco -> BAMOE 9.3.1 bulk conversion.
# Defaults:
# - input dir:  alfresco-source/workflows
# - output dir: bamoe-target/src/main/resources
# - pattern:    *.bpmn20.xml

INPUT_DIR="${1:-alfresco-source/workflows}"
OUTPUT_DIR="${2:-bamoe-target/src/main/resources}"
PATTERN="${3:-*.bpmn20.xml}"

if command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="python3"
elif command -v python >/dev/null 2>&1; then
  PYTHON_BIN="python"
else
  echo "[office-run] ERROR: python/python3 not found in PATH."
  exit 2
fi

echo "[office-run] Using Python: ${PYTHON_BIN}"
echo "[office-run] Input dir: ${INPUT_DIR}"
echo "[office-run] Output dir: ${OUTPUT_DIR}"
echo "[office-run] Pattern: ${PATTERN}"

"${PYTHON_BIN}" "./run_bamoe_migration_931.py" \
  --input "${INPUT_DIR}" \
  --recursive \
  --pattern "${PATTERN}" \
  --out-dir "${OUTPUT_DIR}"

echo "[office-run] Done."
echo "[office-run] Report: $(pwd)/bamoe-931-migration-report.json"
