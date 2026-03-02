# Alfresco -> BAMOE 9.3.1 Exhaustive Coverage Addendum

This addendum extends your migration strategy with exhaustive use cases and examples so all common Alfresco/Activiti workflow patterns are explicitly covered.

## 1) Coverage Goals

- Ensure every BPMN activity/event/gateway pattern is classified as `AUTO`, `AUTO+VERIFY`, or `MANUAL`.
- Ensure every engine-specific Activiti extension is mapped or flagged for redesign.
- Ensure migration is accepted only after scenario-based runtime validation.

## 2) Exhaustive Scenario Matrix

| Area | Alfresco pattern | BAMOE 9.3.1 target | Status | Action |
|---|---|---|---|---|
| Start/End events | `startEvent`, `endEvent` | `bpmn2:startEvent`, `bpmn2:endEvent` | AUTO | Verify IDs and sequence connectivity |
| User task assignee | `activiti:assignee` | `drools:actorId` + `humanPerformer` + `ActorId` data input | AUTO+VERIFY | Verify Actor visible in designer and runtime |
| User task candidates | `activiti:candidateGroups`, `candidateUsers` | `drools:groupId`/`drools:actorId` + `potentialOwner` + inputs | AUTO+VERIFY | Verify candidate resolution in runtime |
| Form key | `activiti:formKey` | BAMOE form strategy (metadata/manual mapping) | MANUAL | Map to KIE Forms/Task UI contract |
| Form properties | `activiti:formProperty` | `drools:metaData` TODO + manual data model | MANUAL | Create process variables + forms schema |
| Task/execution listeners | `taskListener`, `executionListener` | `drools:metaData` TODO + CDI/event listeners | MANUAL | Implement equivalent process/event hooks |
| Service task class/delegate | `activiti:class`, `delegateExpression` | service task + WorkItemHandler/CDI bean | AUTO+VERIFY | Rewrite delegate code and test |
| Script tasks | JavaScript/Groovy scripts | service task + Java handler or MVEL | MANUAL | Rewrite logic and regression-test |
| Exclusive gateway | conditions on sequence flows | `bpmn2:conditionExpression` formal expression | AUTO+VERIFY | Verify UI + runtime branch behavior |
| Inclusive gateway | optional branch conditions | same | AUTO+VERIFY | Validate split/join semantics |
| Parallel gateway | split/join | same | AUTO | Validate synchronization path |
| Event-based gateway | race on events | same | AUTO+VERIFY | Validate trigger race semantics |
| Timer events | boundary/intermediate timers | same | AUTO+VERIFY | Validate interrupting/non-interrupting behavior |
| Message/signal events | message/signal definitions | same | AUTO+VERIFY | Validate correlation and scope |
| Error/escalation events | boundary throw/catch | same | AUTO+VERIFY | Validate propagation and handling |
| Subprocess | embedded subprocess | same | AUTO+VERIFY | Validate variable scoping |
| Call activity | `callActivity calledElement` | same + target process mapping | AUTO+VERIFY | Verify process IDs and in/out data mapping |
| Multi-instance | loop characteristics | same structure | AUTO+VERIFY | Validate completion condition semantics |
| BPMN DI layout | no DI or broken DI | generated/preserved `bpmndi` | AUTO | Open and inspect in BAMOE designer |

## 3) Canonical Mapping Examples

### 3.1 User task assignee

Source (Alfresco):

```xml
<userTask id="userSubmitRequest" activiti:assignee="${requester}" />
```

Target (BAMOE-friendly):

```xml
<bpmn2:userTask id="userSubmitRequest" drools:actorId="requester">
  <bpmn2:humanPerformer>
    <bpmn2:resourceAssignmentExpression>
      <bpmn2:formalExpression>requester</bpmn2:formalExpression>
    </bpmn2:resourceAssignmentExpression>
  </bpmn2:humanPerformer>
  <bpmn2:potentialOwner>
    <bpmn2:resourceAssignmentExpression>
      <bpmn2:formalExpression>requester</bpmn2:formalExpression>
    </bpmn2:resourceAssignmentExpression>
  </bpmn2:potentialOwner>
</bpmn2:userTask>
```

### 3.2 Candidate group

Source:

```xml
<userTask id="userHRReview" activiti:candidateGroups="ROLE_HR" />
```

Target:

```xml
<bpmn2:userTask id="userHRReview" drools:groupId="ROLE_HR">
  <bpmn2:potentialOwner>
    <bpmn2:resourceAssignmentExpression>
      <bpmn2:formalExpression>ROLE_HR</bpmn2:formalExpression>
    </bpmn2:resourceAssignmentExpression>
  </bpmn2:potentialOwner>
</bpmn2:userTask>
```

### 3.3 Sequence flow condition

Source:

```xml
<sequenceFlow id="flow_decision_yes">
  <conditionExpression xsi:type="tFormalExpression">${approved == true}</conditionExpression>
</sequenceFlow>
```

Target:

```xml
<bpmn2:sequenceFlow id="flow_decision_yes" name="approved == true">
  <bpmn2:conditionExpression xsi:type="bpmn2:tFormalExpression" language="http://www.java.com/java">return approved == true;</bpmn2:conditionExpression>
</bpmn2:sequenceFlow>
```

### 3.4 Activiti listener preservation policy

Source:

```xml
<activiti:taskListener event="create" class="org.example.MyListener"/>
```

Target policy:

```xml
<drools:metaData name="migration.taskListener">
  <drools:metaValue>TODO review migrated taskListener: event=create, class=org.example.MyListener</drools:metaValue>
</drools:metaData>
```

## 4) Required Manual Workstreams (No Auto-Skip)

1. Delegate rewrite:
   - Convert each `JavaDelegate` into BAMOE WorkItemHandler/CDI service.
2. Script rewrite:
   - Convert JavaScript/Groovy script tasks to Java handler or validated MVEL.
3. Form migration:
   - Replace `formProperty/formKey` with process-variable contract + KIE forms schema.
4. Listener migration:
   - Convert task/execution listener semantics to CDI/process-event handlers.
5. API migration:
   - Replace Alfresco Java APIs with Alfresco REST API v1 clients.

## 5) Acceptance Test Pack (Must Pass)

- AT-01 Structural parity: all critical IDs present after conversion.
- AT-02 Assignment parity: actor/group assignments visible and executable.
- AT-03 Branch correctness: exclusive/inclusive gateway routes match source intent.
- AT-04 Timer behavior: timeout and interrupting behavior validated.
- AT-05 Error/escalation behavior: boundary handling validated.
- AT-06 Service task behavior: each migrated delegate/handler completes or aborts work item correctly.
- AT-07 Form contract: task input/output variable binding validated.
- AT-08 End-to-end business path: happy and rejection paths complete.

## 6) Definition of Done (Per Workflow)

A workflow is marked `Done` only when:

- Converted BPMN opens without designer errors.
- All user tasks show correct actor/group assignment behavior.
- All gateway conditions are visible and route correctly.
- Manual TODO metadata (`migration.*`) is resolved or accepted with documented mitigation.
- Test evidence exists for all applicable acceptance tests.

## 7) How to Use with Current Workspace

- Strategy doc: `migration-workspace/docs/Alfresco_to_BAMOE_Migration_Strategy.docx`
- Exhaustive addendum (this file): `migration-workspace/docs/ALFRESCO_BAMOE_931_EXHAUSTIVE_COVERAGE.md`
- Tracking dashboard: `migration-workspace/migration-log/inventory.md`
- Migration execution status: `migration-workspace/migration-log/transformation-status.md`

