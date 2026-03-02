# Migration Workspace

Recommended structure for Alfresco -> BAMOE 9.3.1 migration:

- `docs/`
- `alfresco-source/workflows/`
- `alfresco-source/java-delegates/`
- `alfresco-source/forms/`
- `bamoe-target/src/main/resources/`
- `bamoe-target/src/main/java/`
- `migration-log/`

## Local runner

Run migration from this workspace with:

```bash
python run_bamoe_migration_931.py \
  --input sample-alfresco-basic-activities.bpmn20.xml \
  --out-dir .
```

This workspace is self-contained for conversion and includes:

- `run_bamoe_migration_931.py` (runner)
- `convert_alfresco_to_jbpm.py` (converter engine)
- `docs/SKILL.md` (workspace conversion policy)
- `docs/ALFRESCO_BAMOE_931_EXHAUSTIVE_COVERAGE.md` (scenario coverage + acceptance checks)

For folder conversion:

```bash
python run_bamoe_migration_931.py \
  --input alfresco-source/workflows \
  --recursive \
  --out-dir bamoe-target/src/main/resources
```
