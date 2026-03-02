# Alfresco -> BAMOE 9.3.1 Office Execution Steps (No Cursor)

Follow these steps in order on your office machine.

## Step 1: Copy workspace

Copy the full `migration-workspace/` folder to your office machine.

## Step 2: Verify Python

Open terminal and run:

```bash
python --version
```

If `python` is not available, try:

```bash
python3 --version
```

Use the command that works (`python` or `python3`) in the remaining steps.

## Step 3: Open workspace in terminal

```bash
cd migration-workspace
```

## Step 4: Validate required files exist

Make sure these files are present:

- `run_bamoe_migration_931.py`
- `convert_alfresco_to_jbpm.py`
- `docs/SKILL.md`
- `docs/ALFRESCO_BAMOE_931_EXHAUSTIVE_COVERAGE.md`

## Step 5: Put source Alfresco BPMN files

Place all input files in:

- `alfresco-source/workflows/`

Expected source extension: `.bpmn20.xml` (default pattern).

## Step 6: Run single-file conversion (quick test)

```bash
python run_bamoe_migration_931.py \
  --input sample-alfresco-basic-activities.bpmn20.xml \
  --out-dir .
```

Expected outputs:

- `sample-alfresco-basic-activities-bamoe931.bpmn`
- `bamoe-931-migration-report.json`

## Step 7: Run full folder conversion

```bash
python run_bamoe_migration_931.py \
  --input alfresco-source/workflows \
  --recursive \
  --out-dir bamoe-target/src/main/resources
```

Optional custom pattern (if your files use `.bpmn`):

```bash
python run_bamoe_migration_931.py \
  --input alfresco-source/workflows \
  --recursive \
  --pattern "*.bpmn" \
  --out-dir bamoe-target/src/main/resources
```

## Step 8: Review report

Open:

- `bamoe-931-migration-report.json`

Check:

- `"failed": 0`
- `missing_ids_count` is `0` for each result
- review `risk.warnings` for manual follow-up

## Step 9: Validate in BAMOE designer

For each generated BPMN under `bamoe-target/src/main/resources`:

- Open in BAMOE designer
- Verify user assignments (Actor/Group)
- Verify gateway conditions are visible
- Verify timer values are visible
- Verify diagram loads correctly

## Step 10: Execute manual remediation

If report contains warnings, address these first:

- `migration.taskListener` metadata -> implement equivalent CDI/event handling
- `migration.formProperty` metadata -> map to BAMOE form/variable model
- service tasks from `activiti:class` / `delegateExpression` -> implement WorkItemHandlers/services
- subprocess/call activity/timer runtime semantics -> run functional tests

## Step 11: Track progress

Update these files after each batch:

- `migration-log/inventory.md`
- `migration-log/transformation-status.md`

## Step 12: Ready-for-deployment checklist

Before promoting BPMN:

- All files converted successfully (`failed = 0`)
- No missing IDs in coverage summary
- BAMOE designer validation completed
- Manual remediation done for listeners/forms/delegates
- Acceptance checks from `docs/ALFRESCO_BAMOE_931_EXHAUSTIVE_COVERAGE.md` completed
