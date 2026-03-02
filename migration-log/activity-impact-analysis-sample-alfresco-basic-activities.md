# Activity Impact Analysis: `sample-alfresco-basic-activities.bpmn20.xml`

Source: `sample-alfresco-basic-activities.bpmn20.xml`  
Target: `sample-alfresco-basic-activities-bamoe931.bpmn`  
Run status: `PASS`  
ID parity: `48/48` (no drops)

## Coverage Summary

- Structural conversion: `Complete` for all detected activity/gateway/event types in this sample.
- Activity count parity: `24 sequenceFlow`, `3 userTask`, `3 serviceTask`, `1 scriptTask`, `1 manualTask`, `1 callActivity`, `1 boundaryEvent`, gateways/events all preserved.
- Runtime risk level: `high` (driven by listener/form extensions and runtime semantics validation).

## Per-Activity Mapping Status

| Source ID | Type | Migration status | Target notes | Action |
|---|---|---|---|---|
| `startEvent` | startEvent | ✅ Converted | `bpmn2:startEvent` preserved | None |
| `taskInit` | task | ✅ Converted | `bpmn2:task` preserved | None |
| `userSubmitRequest` | userTask | ✅ Converted | `drools:actorId`, performer/owner, ActorId input mapping present | Runtime assignment test |
| `timerOnSubmit` | boundary timer | ✅ Converted | `timeDuration` preserved as `PT24H` + `xsi:type` formal expression | Timer firing test |
| `serviceValidate` | serviceTask | ⚠️ Converted + verify | `implementation` mapped from `activiti:class` | Rewrite/validate delegate |
| `serviceAutoReject` | serviceTask | ⚠️ Converted + verify | `implementation` mapped from `activiti:class` | Rewrite/validate delegate |
| `gatewayApproved` | exclusiveGateway | ✅ Converted | Conditions preserved and normalized | Branch test |
| `sendRejectNotice` | sendTask | ✅ Converted | Structure preserved | Runtime message behavior test |
| `receiveAck` | receiveTask | ✅ Converted | Structure preserved | Runtime receive semantics test |
| `gatewayParallelSplit` | parallelGateway | ✅ Converted | Split preserved | None |
| `scriptPrepareData` | scriptTask | ⚠️ Converted + verify | Script preserved as BPMN scriptTask | Rewrite to handler recommended |
| `manualArrangeDesk` | manualTask | ✅ Converted | Structure preserved | None |
| `gatewayParallelJoin` | parallelGateway | ✅ Converted | Join preserved | Join path test |
| `gatewayInclusiveSplit` | inclusiveGateway | ✅ Converted | Conditions preserved and normalized | Inclusive branch test |
| `serviceITSetup` | serviceTask | ⚠️ Converted + verify | Delegate expression mapped to implementation | Replace with BAMOE handler |
| `userHRReview` | userTask | ✅ Converted | `drools:groupId`, potentialOwner, GroupId input mapping | Candidate group runtime test |
| `gatewayInclusiveJoin` | inclusiveGateway | ✅ Converted | Join preserved | Join path test |
| `subProcessOnboarding` | subProcess | ⚠️ Converted + verify | Embedded subprocess preserved | Variable scope/runtime test |
| `subStart` | startEvent (subprocess) | ✅ Converted | Preserved | None |
| `subTask1` | userTask | ✅ Converted | `drools:actorId` + owner/perf mappings | Runtime assignment test |
| `subEnd` | endEvent (subprocess) | ✅ Converted | Preserved | None |
| `callSharedProcess` | callActivity | ⚠️ Converted + verify | `calledElement` preserved | Validate called process resolution |
| `endSuccess` | endEvent | ✅ Converted | Preserved | None |
| `endRejected` | endEvent | ✅ Converted | Preserved | None |

## Sequence/Gateway Condition Quality

- Condition expressions found and preserved on:
  - `flow_decision_yes`
  - `flow_decision_no`
  - `flow_to_it_setup`
  - `flow_to_hr_review`
- All conditions are in BAMOE-friendly Java-style `return ...;`.

## Extension/Manual Remediation Hotspots

- `taskListener` converted to `drools:metaData` TODO (`migration.taskListener`) -> manual CDI/event equivalent required.
- `formProperty` entries converted to `drools:metaData` TODO (`migration.formProperty`) -> manual form/variable model mapping required.
- `activiti:class` / `delegateExpression` service tasks require handler implementation in BAMOE runtime.

## Recommended Next Actions

1. Implement service-task handlers for `serviceValidate`, `serviceAutoReject`, `serviceITSetup`.
2. Replace/implement listener behavior from `migration.taskListener`.
3. Migrate form properties (`requestId`, `approved`) to process-variable and task-form contract.
4. Execute acceptance tests from `docs/ALFRESCO_BAMOE_931_EXHAUSTIVE_COVERAGE.md` (AT-01 to AT-08).
