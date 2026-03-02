# Office Machine Runbook (No Cursor Required)

Use this runbook to execute migration from `migration-workspace` only.

## 1) Prerequisites

- Python 3.9+ installed
- Folder copied to office machine: `migration-workspace/`

No Cursor is required. Cursor rule files are optional metadata and do not affect script execution.

## 2) Folder Checklist

Confirm these files exist inside `migration-workspace/`:

- `run_bamoe_migration_931.py`
- `convert_alfresco_to_jbpm.py`
- `docs/SKILL.md`
- `docs/ALFRESCO_BAMOE_931_EXHAUSTIVE_COVERAGE.md`

## 3) Run Single File Migration

```bash
cd migration-workspace
python run_bamoe_migration_931.py \
  --input sample-alfresco-basic-activities.bpmn20.xml \
  --out-dir .
```

Expected outputs:

- `sample-alfresco-basic-activities-bamoe931.bpmn`
- `bamoe-931-migration-report.json`

## 4) Run Bulk Migration (Folder)

```bash
cd migration-workspace
python run_bamoe_migration_931.py \
  --input alfresco-source/workflows \
  --recursive \
  --out-dir bamoe-target/src/main/resources
```

## 5) Verify Conversion Quality

- Open generated BPMN in BAMOE designer.
- Check assignment fields (Actor/Group), gateway conditions, and diagram layout.
- Review `bamoe-931-migration-report.json` coverage/risk warnings.
- Use `docs/ALFRESCO_BAMOE_931_EXHAUSTIVE_COVERAGE.md` acceptance checks before go-live.

## 6) If Something Fails

- Ensure input file is valid BPMN XML and has a `process` element.
- Re-run with a single file first to isolate issues.
- Check report for `FAILED` entries and error details.
- For unsupported Activiti extensions, use generated `drools:metaData` TODOs for manual remediation.
