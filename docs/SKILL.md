---
name: alfresco-to-bamoe-931-conversion
description: Workspace-local conversion policy for Alfresco/Activiti to BAMOE 9.3.1 BPMN migration.
---

# Workspace Conversion Policy

Use this file as the local conversion policy for all migration work under `migration-workspace/`.

## Authoritative references

- Strategy: `docs/Alfresco_to_BAMOE_Migration_Strategy.docx`
- Exhaustive coverage: `docs/ALFRESCO_BAMOE_931_EXHAUSTIVE_COVERAGE.md`

## Required mapping behavior

- Convert `activiti:assignee` to BAMOE-compatible user task assignment (`drools:actorId`, performer/owner, actor input mapping).
- Convert `activiti:candidateGroups` and `activiti:candidateUsers` to `drools:groupId`/`drools:actorId` and `potentialOwner`.
- Keep all gateway condition expressions as `bpmn2:tFormalExpression` with Java-style `return ...;`.
- Preserve sequence-flow IDs and branch behavior.
- Preserve BPMN DI when present; generate DI when missing.
- Convert unsupported Activiti extensions (listeners/formProperty/etc.) to `drools:metaData` TODO markers.

## Output policy

- Keep all newly generated artifacts in `migration-workspace/`.
- Write migration reports to `migration-workspace/bamoe-931-migration-report.json`.
- Track statuses in `migration-workspace/migration-log/`.
