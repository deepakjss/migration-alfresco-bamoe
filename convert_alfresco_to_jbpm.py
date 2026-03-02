#!/usr/bin/env python3
"""
Alfresco-to-JBPM conversion script.

Loads conversion rules from SKILL.md (JSON block), parses Alfresco/Activiti
workflow input (XML), converts to jBPM BPMN 2.0 XML, and/or outputs a conversion report.

Usage:
  # Produce jBPM BPMN file (primary use)
  python convert_alfresco_to_jbpm.py --input workflow.bpmn20.xml --out process.bpmn2 --bpmn

  # Produce conversion report only
  python convert_alfresco_to_jbpm.py --input workflow.bpmn20.xml --out report.json
"""

import argparse
import json
import os
import re
import sys
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple
from xml.dom import minidom
from xml.etree import ElementTree as ET


SKILL_PATH_DEFAULT = os.path.join(os.path.dirname(__file__), "SKILL.md")

# jBPM BPMN 2.0 namespaces (script uses these for output XML)
BPMN_NS = "http://www.omg.org/spec/BPMN/20100524/MODEL"
BPMNDI_NS = "http://www.omg.org/spec/BPMN/20100524/DI"
DC_NS = "http://www.omg.org/spec/DD/20100524/DC"
DI_NS = "http://www.omg.org/spec/DD/20100524/DI"
TNS_NS = "http://www.jboss.org/drools"  # jBPM extensions (e.g. potentialOwner, taskName)
ACTIVITI_NS = "http://activiti.org/bpmn"
FLOWABLE_NS = "http://flowable.org/bpmn"
XSI_NS = "http://www.w3.org/2001/XMLSchema-instance"


def _log(message: str) -> None:
    print(f"[convert] {message}", file=sys.stderr)


def load_skill_rules(skill_path: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Load conversion rules from SKILL.md.

    Expects a ```json ... ``` fenced block with { "rules": [...], "defaults": {...} }.
    Returns (rules_list, defaults_dict).
    """
    if not os.path.exists(skill_path):
        _log(f"Skill file not found: {skill_path}")
        return [], {}

    try:
        with open(skill_path, "r", encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        _log(f"Cannot read skill file: {e}")
        return [], {}

    match = re.search(r"```json(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if not match:
        _log("No JSON block found in SKILL.md")
        return [], {}

    try:
        data = json.loads(match.group(1))
    except json.JSONDecodeError as e:
        _log(f"Invalid JSON in SKILL.md: {e}")
        return [], {}

    if not isinstance(data, dict):
        return [], {}

    rules = data.get("rules")
    if not isinstance(rules, list):
        rules = []
    defaults = data.get("defaults")
    if not isinstance(defaults, dict):
        defaults = {}
    return rules, defaults


def read_input(input_path: str) -> str:
    """Read input from file or stdin (-)."""
    if input_path == "-":
        return sys.stdin.read()
    try:
        with open(input_path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError as e:
        _log(f"Cannot read input: {e}")
        return ""


def _bpmn(local: str) -> str:
    """BPMN 2.0 qualified tag."""
    return f"{{{BPMN_NS}}}{local}"


def _tns(local: str) -> str:
    """jBPM extension (tns) qualified tag."""
    return f"{{{TNS_NS}}}{local}"


def _bpmndi(local: str) -> str:
    """BPMN DI qualified tag."""
    return f"{{{BPMNDI_NS}}}{local}"


def _dc(local: str) -> str:
    """DC qualified tag."""
    return f"{{{DC_NS}}}{local}"


def _di(local: str) -> str:
    """DI qualified tag."""
    return f"{{{DI_NS}}}{local}"


def _parse_xml_relaxed(content: str) -> Optional[ET.Element]:
    """Parse XML; if unbound prefix, try wrapping with common BPMN/Activiti namespaces."""
    try:
        return ET.fromstring(content)
    except ET.ParseError:
        pass
    # Try with common namespace prefixes for Alfresco/Activiti BPMN
    ns = (
        'xmlns:activiti="http://activiti.org/bpmn" '
        'xmlns:flowable="http://flowable.org/bpmn" '
        'xmlns:bpmn2="http://www.omg.org/spec/BPMN/20100524/MODEL"'
    )
    wrapped = f'<root {ns}>{content}</root>'
    try:
        root = ET.fromstring(wrapped)
        return root
    except ET.ParseError:
        return None


def _get_local_name(tag: str) -> str:
    """Extract local name from Clark notation or plain tag."""
    return tag.split("}")[-1] if "}" in tag else tag


def _get_attr(elem: ET.Element, name: str) -> Optional[str]:
    """Get attribute by local name or full name (e.g. activiti:assignee)."""
    for k, v in elem.attrib.items():
        if k == name or k.endswith("}" + name) or k.split("}")[-1] == name:
            return v
    return None


def _strip_expr(value: str) -> str:
    """Strip ${...} wrappers for UI-facing assignment fields."""
    text = (value or "").strip()
    if text.startswith("${") and text.endswith("}"):
        return text[2:-1].strip()
    return text


def _copy_attrs_to_bpmn(elem: ET.Element, out: ET.Element, drop_activiti: bool = True) -> None:
    """Copy attributes to output element; drop activiti/flowable extension attrs if requested."""
    for k, v in elem.attrib.items():
        local = _get_local_name(k)
        if drop_activiti and (ACTIVITI_NS in k or FLOWABLE_NS in k or local in (
            "assignee", "candidateUsers", "candidateGroups", "formKey", "formKeyExpression",
            "dueDate", "priority", "extensionId", "async", "exclusive",
        )):
            continue
        # Preserve all non-Activiti attributes by default to avoid losing
        # core BPMN semantics (e.g., attachedToRef, cancelActivity, calledElement).
        out.set(k if "}" in k else local, v)


def _add_human_performer(parent: ET.Element, expression: str) -> None:
    """Append humanPerformer/resourceAssignmentExpression/formalExpression (BPMN 2.0)."""
    hp = ET.SubElement(parent, _bpmn("humanPerformer"))
    rae = ET.SubElement(hp, _bpmn("resourceAssignmentExpression"))
    fe = ET.SubElement(rae, _bpmn("formalExpression"))
    fe.text = expression or ""


def _add_potential_owners(parent: ET.Element, expression: str) -> None:
    """Append potentialOwner/resourceAssignmentExpression/formalExpression (BPMN 2.0)."""
    po = ET.SubElement(parent, _bpmn("potentialOwner"))
    rae = ET.SubElement(po, _bpmn("resourceAssignmentExpression"))
    fe = ET.SubElement(rae, _bpmn("formalExpression"))
    fe.text = expression or ""


def _add_user_task_io_mappings(
    user_task: ET.Element,
    task_id: str,
    task_name: str,
    actor_id: Optional[str],
    group_id: Optional[str],
) -> None:
    """Add jBPM/BAMOE-style user task ioSpecification and input associations."""
    if not task_id:
        return
    io = ET.SubElement(user_task, _bpmn("ioSpecification"), {"id": f"{task_id}_ioSpec"})
    task_name_input = f"{task_id}_TaskNameInputX"
    skippable_input = f"{task_id}_SkippableInputX"
    actor_input = f"{task_id}_ActorIdInputX"
    group_input = f"{task_id}_GroupIdInputX"

    ET.SubElement(
        io,
        _bpmn("dataInput"),
        {
            "id": task_name_input,
            _tns("dtype"): "Object",
            "name": "TaskName",
        },
    )
    ET.SubElement(
        io,
        _bpmn("dataInput"),
        {
            "id": skippable_input,
            _tns("dtype"): "Object",
            "name": "Skippable",
        },
    )
    if actor_id:
        ET.SubElement(
            io,
            _bpmn("dataInput"),
            {
                "id": actor_input,
                _tns("dtype"): "Object",
                "name": "ActorId",
            },
        )
    if group_id:
        ET.SubElement(
            io,
            _bpmn("dataInput"),
            {
                "id": group_input,
                _tns("dtype"): "Object",
                "name": "GroupId",
            },
        )

    input_set = ET.SubElement(io, _bpmn("inputSet"), {"id": f"{task_id}_inputSet"})
    for ref in (task_name_input, skippable_input, actor_input if actor_id else "", group_input if group_id else ""):
        if ref:
            r = ET.SubElement(input_set, _bpmn("dataInputRefs"))
            r.text = ref

    def _add_input_assoc(input_id: str, value: str, assoc_suffix: str) -> None:
        assoc = ET.SubElement(user_task, _bpmn("dataInputAssociation"), {"id": f"{task_id}_{assoc_suffix}_dia"})
        target = ET.SubElement(assoc, _bpmn("targetRef"))
        target.text = input_id
        assignment = ET.SubElement(assoc, _bpmn("assignment"), {"id": f"{task_id}_{assoc_suffix}_assign"})
        frm = ET.SubElement(assignment, _bpmn("from"), {f"{{{XSI_NS}}}type": "bpmn2:tFormalExpression"})
        frm.text = value
        to = ET.SubElement(assignment, _bpmn("to"), {f"{{{XSI_NS}}}type": "bpmn2:tFormalExpression"})
        to.text = input_id

    _add_input_assoc(task_name_input, task_name or task_id, "taskname")
    _add_input_assoc(skippable_input, "true", "skippable")
    if actor_id:
        _add_input_assoc(actor_input, actor_id, "actor")
    if group_id:
        _add_input_assoc(group_input, group_id, "group")


def _clone_raw(elem: ET.Element) -> ET.Element:
    """Deep clone element preserving namespace/attributes/text."""
    return ET.fromstring(ET.tostring(elem, encoding="unicode"))


def _convert_user_task(elem: ET.Element, defaults: Dict[str, Any]) -> ET.Element:
    """Convert Alfresco/Activiti userTask to jBPM BPMN 2.0 userTask."""
    out = ET.Element(_bpmn("userTask"))
    _copy_attrs_to_bpmn(elem, out, drop_activiti=True)
    assignee = _get_attr(elem, "assignee")
    candidate_users = _get_attr(elem, "candidateUsers")
    candidate_groups = _get_attr(elem, "candidateGroups")
    candidates = candidate_users or candidate_groups
    performer_value = _strip_expr(assignee) if defaults.get("pam_compatibility", False) and assignee else assignee
    owner_value = _strip_expr(candidates) if defaults.get("pam_compatibility", False) and candidates else candidates
    if performer_value:
        # Keep both performer and owner for BAMOE designer compatibility.
        _add_human_performer(out, performer_value)
        _add_potential_owners(out, performer_value)
    elif owner_value:
        _add_potential_owners(out, owner_value)
    # IBM PAM / jBPM designer reads these assignment properties directly.
    if defaults.get("pam_assignment_attributes", False):
        if assignee:
            out.set(_tns("actorId"), _strip_expr(assignee))
        if candidate_users:
            out.set(_tns("actorId"), _strip_expr(candidate_users))
        if candidate_groups:
            out.set(_tns("groupId"), _strip_expr(candidate_groups))
    if defaults.get("pam_compatibility", False):
        _add_user_task_io_mappings(
            out,
            out.get("id", ""),
            out.get("name", out.get("id", "")),
            out.get(_tns("actorId")),
            out.get(_tns("groupId")),
        )
    # jBPM taskName (optional) - map from activiti:formKey if present
    form_key = _get_attr(elem, "formKey") or _get_attr(elem, "formKeyExpression")
    if form_key and defaults.get("map_formKey_to_taskName") and not defaults.get("pam_compatibility", False):
        tns_task = ET.SubElement(out, _tns("taskName"))
        tns_task.text = form_key
    for child in elem:
        local = _get_local_name(child.tag)
        if local in ("documentation", "extensionElements"):
            converted = _convert_element(child, defaults)
            if converted is not None:
                out.append(converted)
    return out


def _convert_script_task(elem: ET.Element, defaults: Dict[str, Any]) -> ET.Element:
    """Convert scriptTask to jBPM bpmn2:scriptTask."""
    out = ET.Element(_bpmn("scriptTask"))
    _copy_attrs_to_bpmn(elem, out, drop_activiti=True)
    script = _get_attr(elem, "scriptFormat")
    if script:
        out.set(_bpmn("scriptFormat"), script)
    for child in elem:
        local = _get_local_name(child.tag)
        if local == "script":
            script_elem = ET.SubElement(out, _bpmn("script"))
            if child.text:
                script_elem.text = child.text
            break
    return out


def _convert_service_task(elem: ET.Element, defaults: Dict[str, Any]) -> ET.Element:
    """Convert serviceTask to jBPM bpmn2:serviceTask."""
    out = ET.Element(_bpmn("serviceTask"))
    _copy_attrs_to_bpmn(elem, out, drop_activiti=True)
    impl = _get_attr(elem, "class") or _get_attr(elem, "expression") or _get_attr(elem, "delegateExpression")
    if impl:
        out.set(_bpmn("implementation"), impl)
    return out


def _flow_name_from_condition(text: str, max_len: int = 80) -> str:
    """Build a compact flow label from a condition expression."""
    value = (text or "").strip()
    if value.lower().startswith("return "):
        value = value[7:].strip()
    if value.endswith(";"):
        value = value[:-1].strip()
    if len(value) > max_len:
        return value[: max_len - 3].rstrip() + "..."
    return value


def _normalize_condition_text(text: str) -> str:
    """
    Convert expression wrappers like ${...} into KIE-friendly Java expression text.
    KIE property panel commonly expects a Java boolean expression body.
    """
    value = (text or "").strip()
    if value.startswith("${") and value.endswith("}"):
        value = value[2:-1].strip()
    if value.lower().startswith("return "):
        return value
    if value:
        return f"return {value};"
    return value


def _find_bpmndi_children(root: ET.Element) -> List[ET.Element]:
    """Return BPMNDiagram children from the definitions root, if any."""
    diagrams: List[ET.Element] = []
    for child in list(root):
        if _get_local_name(child.tag) == "BPMNDiagram":
            diagrams.append(child)
    return diagrams


def _convert_element(elem: ET.Element, defaults: Dict[str, Any]) -> Optional[ET.Element]:
    """Convert one Alfresco element to jBPM BPMN element. Returns None to skip."""
    local = _get_local_name(elem.tag)
    if local == "userTask":
        return _convert_user_task(elem, defaults)
    if local == "scriptTask":
        return _convert_script_task(elem, defaults)
    if local == "serviceTask":
        return _convert_service_task(elem, defaults)
    if local == "documentation":
        if not defaults.get("preserve_documentation", True):
            return None
        out = ET.Element(_bpmn("documentation"))
        if elem.text:
            out.text = elem.text
        return out
    if local == "extensionElements":
        if not defaults.get("preserve_extension_elements", True):
            return None
        # Preserve extension payload as-is for generic conversion.
        # For PAM/BAMOE, rewrite Activiti-specific extensions into drools metadata
        # so designers don't keep unknown extension tags.
        out = ET.Element(_bpmn("extensionElements"))
        for child in elem:
            child_local = _get_local_name(child.tag)
            if defaults.get("pam_compatibility", False) and (
                ACTIVITI_NS in child.tag or FLOWABLE_NS in child.tag or child_local in ("formProperty", "taskListener", "executionListener")
            ):
                md = ET.SubElement(out, _tns("metaData"), {"name": f"migration.{child_local}"})
                mv = ET.SubElement(md, _tns("metaValue"))
                parts = []
                for ak, av in child.attrib.items():
                    parts.append(f"{_get_local_name(ak)}={av}")
                mv.text = f"TODO review migrated {child_local}" + (f": {', '.join(parts)}" if parts else "")
            else:
                out.append(_clone_raw(child))
        return out
    if local == "conditionExpression":
        out = ET.Element(_bpmn("conditionExpression"))
        _copy_attrs_to_bpmn(elem, out, drop_activiti=True)
        # Keep original condition semantics by default; optionally normalize.
        xsi_type_key = f"{{{XSI_NS}}}type"
        if not out.attrib.get(xsi_type_key):
            out.set(
                xsi_type_key,
                "bpmn2:tFormalExpression" if defaults.get("pam_compatibility", False) else "tFormalExpression",
            )
        # IBM PAM/KIE designer populates gateway condition UI more reliably
        # when language is set and expression is Java-style return statement.
        if defaults.get("pam_compatibility", False):
            if not out.attrib.get("language"):
                out.set("language", "http://www.java.com/java")
            if elem.text and elem.text.strip():
                out.text = _normalize_condition_text(elem.text)
        else:
            if elem.text and elem.text.strip():
                if defaults.get("normalize_condition_expression", False):
                    if not out.attrib.get("language"):
                        out.set("language", "http://www.java.com/java")
                    out.text = _normalize_condition_text(elem.text)
                else:
                    out.text = elem.text.strip()
        return out
    if local in ("timeDuration", "timeCycle", "timeDate"):
        out = ET.Element(_bpmn(local))
        _copy_attrs_to_bpmn(elem, out, drop_activiti=True)
        if defaults.get("pam_compatibility", False):
            xsi_type_key = f"{{{XSI_NS}}}type"
            if not out.attrib.get(xsi_type_key):
                out.set(xsi_type_key, "bpmn2:tFormalExpression")
        if elem.text and elem.text.strip():
            out.text = elem.text.strip()
        return out
    if local == "sequenceFlow":
        out = ET.Element(_bpmn("sequenceFlow"))
        _copy_attrs_to_bpmn(elem, out, drop_activiti=True)
        condition_value = ""
        for child in elem:
            converted = _convert_element(child, defaults)
            if converted is not None:
                if _get_local_name(converted.tag) == "conditionExpression":
                    condition_value = (converted.text or "").strip()
                out.append(converted)
        if (
            defaults.get("set_condition_as_flow_name", True)
            and condition_value
            and not out.get("name")
        ):
            out.set("name", _flow_name_from_condition(condition_value))
        return out
    # Generic BPMN elements: same structure, switch namespace
    generic = (
        "process", "startEvent", "endEvent", "exclusiveGateway", "parallelGateway",
        "inclusiveGateway", "documentation", "conditionExpression",
        "timerEventDefinition", "messageEventDefinition", "signalEventDefinition",
        "formalExpression", "humanPerformer", "potentialOwner", "resourceAssignmentExpression",
        "script", "timeCycle", "timeDuration",
    )
    if local in generic:
        out = ET.Element(_bpmn(local))
        _copy_attrs_to_bpmn(elem, out, drop_activiti=True)
        if elem.text and elem.text.strip():
            out.text = elem.text
        for child in elem:
            converted = _convert_element(child, defaults)
            if converted is not None:
                out.append(converted)
            elif _get_local_name(child.tag) == "conditionExpression" and (child.text or len(child) == 0):
                cond = ET.SubElement(out, _bpmn("conditionExpression"))
                cond.text = child.text or ""
            elif _get_local_name(child.tag) == "formalExpression" and (child.text or len(child) == 0):
                fe = ET.SubElement(out, _bpmn("formalExpression"))
                fe.text = child.text or ""
        return out
    # Fallback: clone with BPMN namespace to avoid dropping elements
    out = ET.Element(_bpmn(local))
    _copy_attrs_to_bpmn(elem, out, drop_activiti=True)
    if elem.text and elem.text.strip():
        out.text = elem.text
    for child in elem:
        c2 = _convert_element(child, defaults)
        if c2 is not None:
            out.append(c2)
    return out


def _find_process(root: ET.Element) -> Optional[ET.Element]:
    """Find first process element in definitions or root."""
    if _get_local_name(root.tag) == "process":
        return root
    for elem in root.iter():
        if _get_local_name(elem.tag) == "process":
            return elem
    return None


def _normalize_expression_types(root: ET.Element, pam_compatibility: bool = False) -> None:
    """
    Normalize expression xsi:type values to namespace-qualified form.
    Some BPMN viewers fail to load when xsi:type uses unqualified
    'tFormalExpression' while BPMN elements are prefix-qualified.
    """
    xsi_type_key = f"{{{XSI_NS}}}type"
    for elem in root.iter():
        local = _get_local_name(elem.tag)
        if local in ("conditionExpression", "formalExpression"):
            cur = elem.attrib.get(xsi_type_key, "")
            if pam_compatibility:
                if cur in ("", "tFormalExpression", "bpmn:tFormalExpression"):
                    elem.set(xsi_type_key, "bpmn2:tFormalExpression")
            else:
                if cur in ("", "bpmn2:tFormalExpression", "bpmn:tFormalExpression"):
                    elem.set(xsi_type_key, "tFormalExpression")


def _build_minimal_bpmndi(definitions: ET.Element, process_elem: ET.Element) -> None:
    """
    Add a minimal BPMNDiagram/BPMNPlane with shapes and edges.
    Some Eclipse/jBPM editors fail to load when DI content is absent.
    """
    process_id = process_elem.get("id", "process_1")
    diagram = ET.SubElement(definitions, _bpmndi("BPMNDiagram"), {"id": f"{process_id}_diagram"})
    plane = ET.SubElement(
        diagram,
        _bpmndi("BPMNPlane"),
        {"id": f"{process_id}_plane", "bpmnElement": process_id},
    )

    node_order: List[ET.Element] = []
    seq_flows: List[ET.Element] = []
    for child in process_elem:
        local = _get_local_name(child.tag)
        if local == "sequenceFlow":
            seq_flows.append(child)
        elif local in (
            "startEvent",
            "endEvent",
            "boundaryEvent",
            "intermediateCatchEvent",
            "intermediateThrowEvent",
            "userTask",
            "scriptTask",
            "serviceTask",
            "sendTask",
            "receiveTask",
            "businessRuleTask",
            "manualTask",
            "exclusiveGateway",
            "parallelGateway",
            "inclusiveGateway",
            "eventBasedGateway",
            "subProcess",
            "callActivity",
            "task",
        ):
            node_order.append(child)

    coords: Dict[str, Tuple[int, int, int, int]] = {}
    # Wrapped grid layout so large processes stay visible in designers.
    cols = 6
    x0 = 120
    y0 = 120
    x_gap = 240
    y_gap = 170
    for idx, node in enumerate(node_order):
        node_id = node.get("id")
        if not node_id:
            continue
        local = _get_local_name(node.tag)
        if local in ("startEvent", "endEvent", "boundaryEvent", "intermediateCatchEvent", "intermediateThrowEvent"):
            w, h = 36, 36
        elif "Gateway" in local or local.endswith("gateway"):
            w, h = 50, 50
        else:
            w, h = 120, 80
        col = idx % cols
        row = idx // cols
        x = x0 + (col * x_gap)
        y = y0 + (row * y_gap)
        # Keep boundary events close to attached activities when possible.
        if local == "boundaryEvent":
            attached_to = node.get("attachedToRef")
            host = coords.get(attached_to) if attached_to else None
            if host:
                x = host[0] + host[2] - 18
                y = host[1] - 18
        coords[node_id] = (x, y, w, h)
        shape = ET.SubElement(
            plane,
            _bpmndi("BPMNShape"),
            {"id": f"{node_id}_di", "bpmnElement": node_id},
        )
        ET.SubElement(
            shape,
            _dc("Bounds"),
            {
                "x": str(x),
                "y": str(y),
                "width": str(w),
                "height": str(h),
            },
        )

    for flow in seq_flows:
        flow_id = flow.get("id")
        src = flow.get("sourceRef")
        tgt = flow.get("targetRef")
        if not flow_id or not src or not tgt:
            continue
        edge = ET.SubElement(
            plane,
            _bpmndi("BPMNEdge"),
            {"id": f"{flow_id}_di", "bpmnElement": flow_id},
        )
        src_box = coords.get(src)
        tgt_box = coords.get(tgt)
        if src_box and tgt_box:
            sx = src_box[0] + src_box[2]
            sy = src_box[1] + src_box[3] // 2
            tx = tgt_box[0]
            ty = tgt_box[1] + tgt_box[3] // 2
        else:
            sx, sy, tx, ty = 0, 0, 100, 0
        ET.SubElement(edge, _di("waypoint"), {"x": str(sx), "y": str(sy)})
        if sy != ty:
            mid_x = sx + max(60, (tx - sx) // 2)
            ET.SubElement(edge, _di("waypoint"), {"x": str(mid_x), "y": str(sy)})
            ET.SubElement(edge, _di("waypoint"), {"x": str(mid_x), "y": str(ty)})
        ET.SubElement(edge, _di("waypoint"), {"x": str(tx), "y": str(ty)})


def _pretty_xml(xml_text: str) -> str:
    """Return pretty-printed XML; fallback to original on parse issues."""
    try:
        dom = minidom.parseString(xml_text.encode("utf-8"))
        pretty = dom.toprettyxml(indent="  ", encoding="UTF-8").decode("utf-8")
        lines = [line for line in pretty.splitlines() if line.strip()]
        return "\n".join(lines)
    except Exception:
        return xml_text


def _key_bpmn_counts(root: ET.Element) -> Counter:
    """Count key BPMN element categories for coverage checks."""
    keys = {
        "startEvent",
        "endEvent",
        "userTask",
        "scriptTask",
        "serviceTask",
        "manualTask",
        "task",
        "businessRuleTask",
        "receiveTask",
        "sendTask",
        "exclusiveGateway",
        "parallelGateway",
        "inclusiveGateway",
        "eventBasedGateway",
        "subProcess",
        "callActivity",
        "intermediateCatchEvent",
        "intermediateThrowEvent",
        "boundaryEvent",
        "sequenceFlow",
        "conditionExpression",
        "documentation",
        "extensionElements",
    }
    c: Counter = Counter()
    for e in root.iter():
        local = _get_local_name(e.tag)
        if local in keys:
            c[local] += 1
    return c


def _key_bpmn_ids(root: ET.Element) -> set:
    """Collect IDs for key nodes/flows to detect drops during conversion."""
    keys = {
        "startEvent",
        "endEvent",
        "userTask",
        "scriptTask",
        "serviceTask",
        "manualTask",
        "task",
        "businessRuleTask",
        "receiveTask",
        "sendTask",
        "exclusiveGateway",
        "parallelGateway",
        "inclusiveGateway",
        "eventBasedGateway",
        "subProcess",
        "callActivity",
        "intermediateCatchEvent",
        "intermediateThrowEvent",
        "boundaryEvent",
        "sequenceFlow",
    }
    result = set()
    for e in root.iter():
        if _get_local_name(e.tag) in keys:
            item_id = e.get("id")
            if item_id:
                result.add(item_id)
    return result


def _coverage_summary(input_root: ET.Element, output_root: ET.Element) -> Dict[str, Any]:
    """Build conversion coverage summary for key BPMN elements and IDs."""
    in_counts = _key_bpmn_counts(input_root)
    out_counts = _key_bpmn_counts(output_root)
    in_ids = _key_bpmn_ids(input_root)
    out_ids = _key_bpmn_ids(output_root)
    missing_ids = sorted(in_ids - out_ids)
    return {
        "input_counts": dict(in_counts),
        "output_counts": dict(out_counts),
        "input_id_count": len(in_ids),
        "output_id_count": len(out_ids),
        "missing_ids_count": len(missing_ids),
        "missing_ids_preview": missing_ids[:50],
    }


def _migration_risk_summary(input_root: ET.Element) -> Dict[str, Any]:
    """
    Detect scenario-level migration risks requiring manual verification.
    This complements structural coverage checks with semantics-focused warnings.
    """
    counts = Counter(_get_local_name(e.tag) for e in input_root.iter())
    warnings: List[Dict[str, Any]] = []

    def add_warning(code: str, severity: str, message: str, count: int, samples: List[str]) -> None:
        if count <= 0:
            return
        warnings.append(
            {
                "code": code,
                "severity": severity,
                "message": message,
                "count": count,
                "sample_ids": samples[:20],
            }
        )

    # BPMN elements that are usually engine-semantic sensitive
    for tag, code, severity, msg in [
        ("boundaryEvent", "partial-boundary-event", "medium", "Boundary events need behavior verification (interrupting/non-interrupting, compensation, timer)."),
        ("eventBasedGateway", "partial-event-based-gateway", "medium", "Event-based gateway behavior should be tested on target engine."),
        ("callActivity", "partial-call-activity", "medium", "Call activity variable mapping and calledElement resolution may require manual checks."),
        ("subProcess", "partial-subprocess", "medium", "Sub-process scope/variable semantics should be validated."),
        ("multiInstanceLoopCharacteristics", "partial-multi-instance", "high", "Multi-instance cardinality/completion condition semantics need explicit validation."),
        ("timerEventDefinition", "partial-timer-event", "medium", "Timer expression format should be validated in jBPM runtime."),
        ("messageEventDefinition", "partial-message-event", "medium", "Message event references/correlation should be verified."),
        ("signalEventDefinition", "partial-signal-event", "medium", "Signal event scope/broadcast behavior should be verified."),
        ("escalationEventDefinition", "partial-escalation-event", "medium", "Escalation event handling should be verified."),
        ("errorEventDefinition", "partial-error-event", "medium", "Error event mapping and propagation should be verified."),
    ]:
        sample_ids = [e.get("id", "") for e in input_root.iter() if _get_local_name(e.tag) == tag and e.get("id")]
        add_warning(code, severity, msg, counts.get(tag, 0), sample_ids)

    # Activiti/Camunda style extension elements often require engine-specific handling
    ext_locals = ["taskListener", "executionListener", "formProperty", "field", "in", "out"]
    for local in ext_locals:
        sample_ids = []
        hit = 0
        for e in input_root.iter():
            if _get_local_name(e.tag) == local:
                hit += 1
                parent = None
                # Find nearby element id by scanning ancestors is hard in ElementTree;
                # use own id if present as sample.
                if e.get("id"):
                    sample_ids.append(e.get("id", ""))
        severity = "high" if local in ("taskListener", "executionListener") else "medium"
        add_warning(
            f"extension-{local}",
            severity,
            f"Extension '{local}' is engine-specific and may require manual migration logic.",
            hit,
            sample_ids,
        )

    # Non-BPMN attributes from foreign namespaces on core activity/flow nodes
    foreign_attr_count = 0
    foreign_samples: List[str] = []
    trusted_ns = {BPMN_NS, XSI_NS}
    core_nodes = {
        "process",
        "startEvent",
        "endEvent",
        "userTask",
        "scriptTask",
        "serviceTask",
        "sequenceFlow",
        "exclusiveGateway",
        "parallelGateway",
        "inclusiveGateway",
        "eventBasedGateway",
        "subProcess",
        "callActivity",
        "boundaryEvent",
    }
    for e in input_root.iter():
        if _get_local_name(e.tag) not in core_nodes:
            continue
        for attr_key in e.attrib.keys():
            if attr_key.startswith("{"):
                ns = attr_key[1:].split("}")[0]
                local = attr_key.split("}")[-1]
                if ns not in trusted_ns:
                    foreign_attr_count += 1
                    node_id = e.get("id", _get_local_name(e.tag))
                    foreign_samples.append(f"{node_id}:{local}")
    add_warning(
        "foreign-namespaced-attributes",
        "medium",
        "Foreign-namespaced attributes detected (Activiti/Camunda/engine extensions). Verify runtime semantics.",
        foreign_attr_count,
        foreign_samples,
    )

    highest = "low"
    if any(w["severity"] == "high" for w in warnings):
        highest = "high"
    elif any(w["severity"] == "medium" for w in warnings):
        highest = "medium"

    return {
        "risk_level": highest,
        "warning_count": len(warnings),
        "warnings": warnings,
    }


def convert_alfresco_to_jbpm_bpmn(
    content: str, defaults: Dict[str, Any]
) -> Tuple[Optional[str], List[Dict[str, Any]]]:
    """
    Convert Alfresco/Activiti BPMN XML to jBPM BPMN 2.0 XML string.
    Returns (xml_string, report_entries). xml_string is None on parse error.
    """
    report: List[Dict[str, Any]] = []
    root = _parse_xml_relaxed(content)
    if root is None:
        return None, [{"error": "XML parse failed", "rule_id": None}]
    process = _find_process(root)
    if process is None:
        return None, [{"error": "No process element found", "rule_id": None}]
    defaults = dict(defaults)
    if "map_formKey_to_taskName" not in defaults:
        defaults["map_formKey_to_taskName"] = True
    if "preserve_extension_elements" not in defaults:
        defaults["preserve_extension_elements"] = True
    if "preserve_documentation" not in defaults:
        defaults["preserve_documentation"] = True
    if "set_condition_as_flow_name" not in defaults:
        defaults["set_condition_as_flow_name"] = True
    if "normalize_condition_expression" not in defaults:
        defaults["normalize_condition_expression"] = True
    if "preserve_bpmndi_layout" not in defaults:
        defaults["preserve_bpmndi_layout"] = True
    if "pam_assignment_attributes" not in defaults:
        defaults["pam_assignment_attributes"] = False
    if "pam_compatibility" not in defaults:
        defaults["pam_compatibility"] = False

    # Build jBPM definitions root with required namespaces for jBPM BPMN 2.0
    definitions = ET.Element(_bpmn("definitions"))
    definitions.set("targetNamespace", "http://www.jboss.org/jbpm")
    if defaults.get("pam_compatibility", False):
        definitions.set("id", "Definition")
        definitions.set("typeLanguage", "http://www.java.com/javaTypes")
        definitions.set("expressionLanguage", "http://www.mvel.org/2.0")

    process_out = _convert_element(process, defaults)
    if process_out is not None:
        definitions.append(process_out)
        report.append({"converted": "process", "id": process_out.get("id") or process.get("id")})
    else:
        # Fallback: clone process with namespace replacement
        process_out = ET.Element(_bpmn("process"))
        for k, v in process.attrib.items():
            if ACTIVITI_NS not in k and FLOWABLE_NS not in k:
                process_out.set(k if "}" in k else _get_local_name(k), v)
        for child in process:
            conv = _convert_element(child, defaults)
            if conv is not None:
                process_out.append(conv)
        definitions.append(process_out)

    if defaults.get("preserve_bpmndi_layout", True):
        original_diagrams = _find_bpmndi_children(root)
        if original_diagrams:
            for d in original_diagrams:
                definitions.append(_clone_raw(d))
        else:
            _build_minimal_bpmndi(definitions, process_out)
    else:
        _build_minimal_bpmndi(definitions, process_out)

    # Register namespaces so serialization uses bpmn2: and tns: instead of ns0:
    ET.register_namespace("bpmn2", BPMN_NS)
    ET.register_namespace("bpmndi", BPMNDI_NS)
    ET.register_namespace("dc", DC_NS)
    ET.register_namespace("di", DI_NS)
    ET.register_namespace("drools", TNS_NS)
    ET.register_namespace("xsi", XSI_NS)
    _normalize_expression_types(definitions, pam_compatibility=defaults.get("pam_compatibility", False))
    raw = ET.tostring(definitions, encoding="unicode", method="xml")
    # Normalize any ns0 to bpmn2 for BPMN namespace
    raw = re.sub(r"ns0:", "bpmn2:", raw)
    raw = re.sub(r'xmlns:ns0="[^"]*"', 'xmlns:bpmn2="' + BPMN_NS + '"', raw, count=1)
    out_xml = '<?xml version="1.0" encoding="UTF-8"?>\n' + raw
    out_xml = _pretty_xml(out_xml)
    return out_xml, report


def apply_rules_to_xml(content: str, rules: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Parse XML and apply conversion rules; return list of applied mappings.
    """
    applied = []
    root = _parse_xml_relaxed(content)
    if root is None:
        _log("XML parse failed (e.g. unbound prefix). Use valid BPMN with declared namespaces.")
        return [{"error": "XML parse failed", "rule_id": None}]

    # Collect all elements and attributes
    for elem in root.iter():
        tag = elem.tag
        local_name = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
        for rule in rules:
            match_cfg = rule.get("match", {})
            rule_type = match_cfg.get("type")
            if rule_type == "element" and match_cfg.get("localName") == local_name:
                applied.append({
                    "rule_id": rule.get("id"),
                    "description": rule.get("description", ""),
                    "element": local_name,
                    "jbpm_element": rule.get("jbpm_element", ""),
                    "jbpm_mapping": rule.get("jbpm_mapping", ""),
                })
        for attr_name, attr_value in elem.attrib.items():
            local_attr = attr_name.split("}")[-1] if "}" in attr_name else attr_name
            for rule in rules:
                match_cfg = rule.get("match", {})
                if match_cfg.get("type") == "attribute":
                    from_name = match_cfg.get("name", "")
                    if from_name.endswith(local_attr) or from_name == local_attr:
                        applied.append({
                            "rule_id": rule.get("id"),
                            "description": rule.get("description", ""),
                            "attribute": attr_name,
                            "value_sample": attr_value[:80] if attr_value else "",
                            "jbpm_mapping": rule.get("jbpm_mapping", ""),
                        })

    # Namespace rules
    if "}" in content:
        for rule in rules:
            match_cfg = rule.get("match", {})
            if match_cfg.get("type") == "namespace":
                from_ns = match_cfg.get("from", "")
                if from_ns and from_ns in content:
                    applied.append({
                        "rule_id": rule.get("id"),
                        "description": rule.get("description", ""),
                        "namespace_from": from_ns,
                        "replace": rule.get("replace", {}),
                    })
    return applied


def apply_rules_to_text(content: str, rules: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Apply rules by matching keywords in plain text (e.g. element names, attribute names).
    """
    applied = []
    content_lower = content.lower()
    seen = set()

    for rule in rules:
        rule_id = rule.get("id")
        if rule_id in seen:
            continue
        match_cfg = rule.get("match", {})
        rule_type = match_cfg.get("type")

        if rule_type == "element":
            local_name = match_cfg.get("localName", "")
            if local_name and local_name.lower() in content_lower:
                seen.add(rule_id)
                applied.append({
                    "rule_id": rule_id,
                    "description": rule.get("description", ""),
                    "matched": f"element:{local_name}",
                    "jbpm_element": rule.get("jbpm_element", ""),
                    "jbpm_mapping": rule.get("jbpm_mapping", ""),
                })
        elif rule_type == "attribute":
            name = match_cfg.get("name", "")
            if name and name.lower() in content_lower:
                seen.add(rule_id)
                applied.append({
                    "rule_id": rule_id,
                    "description": rule.get("description", ""),
                    "matched": f"attribute:{name}",
                    "jbpm_mapping": rule.get("jbpm_mapping", ""),
                })
        elif rule_type == "namespace":
            from_ns = match_cfg.get("from", "")
            if from_ns and from_ns in content:
                seen.add(rule_id)
                applied.append({
                    "rule_id": rule_id,
                    "description": rule.get("description", ""),
                    "namespace_from": from_ns,
                    "replace": rule.get("replace", {}),
                })
    return applied


def build_report(
    applied: List[Dict[str, Any]],
    defaults: Dict[str, Any],
    input_path: str,
    skill_path: str,
) -> Dict[str, Any]:
    """Build the conversion report structure."""
    return {
        "conversion_report": {
            "applied_rules": applied,
            "rules_count": len(applied),
        },
        "defaults": defaults,
        "_meta": {
            "input": input_path,
            "skill_file": skill_path,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convert Alfresco/Activiti workflow to jBPM using rules from SKILL.md",
    )
    parser.add_argument(
        "--skill",
        default=SKILL_PATH_DEFAULT,
        help="Path to SKILL.md (default: same dir as script)",
    )
    parser.add_argument(
        "--input",
        default="-",
        metavar="PATH",
        help="Input file or - for stdin",
    )
    parser.add_argument(
        "--out",
        default="-",
        metavar="PATH",
        help="Output file or - for stdout (BPMN XML when --bpmn)",
    )
    parser.add_argument(
        "--bpmn",
        action="store_true",
        help="Convert Alfresco file to jBPM BPMN 2.0 XML and write to --out",
    )
    parser.add_argument(
        "--format",
        choices=("json", "text"),
        default="json",
        help="Report output format (ignored when --bpmn)",
    )
    parser.add_argument(
        "--target-engine",
        choices=("jbpm", "pam"),
        default="jbpm",
        help="Target runtime flavor. Use 'pam' for IBM PAM/Business Central friendly output.",
    )
    parser.add_argument(
        "--validate-coverage",
        action="store_true",
        help="Print key input/output coverage summary to stderr in --bpmn mode",
    )
    args = parser.parse_args()

    rules, defaults = load_skill_rules(args.skill)

    content = read_input(args.input)
    if not content.strip():
        _log("Empty input.")
        return 1

    if args.bpmn:
        if args.target_engine == "pam":
            # PAM designer compatibility profile
            defaults["pam_compatibility"] = True
            defaults["pam_assignment_attributes"] = True
            defaults["map_formKey_to_taskName"] = False
            defaults["normalize_condition_expression"] = False
            defaults["set_condition_as_flow_name"] = True
        # Convert to jBPM BPMN 2.0 file
        bpmn_xml, conv_report = convert_alfresco_to_jbpm_bpmn(content, defaults)
        if bpmn_xml is None:
            _log("Conversion failed (parse error or no process).")
            report = build_report(conv_report, defaults, args.input, args.skill)
            if args.out == "-":
                print(json.dumps(report, indent=2))
            return 1
        if args.out == "-":
            print(bpmn_xml)
        else:
            try:
                with open(args.out, "w", encoding="utf-8") as f:
                    f.write(bpmn_xml)
                _log(f"Wrote jBPM BPMN to {args.out}")
            except OSError as e:
                _log(f"Cannot write output: {e}")
                return 1
        if args.validate_coverage:
            input_root = _parse_xml_relaxed(content)
            if input_root is not None:
                output_root = ET.fromstring(bpmn_xml)
                summary = _coverage_summary(input_root, output_root)
                risks = _migration_risk_summary(input_root)
                _log("Coverage summary: " + json.dumps(summary, indent=2))
                _log("Risk summary: " + json.dumps(risks, indent=2))
        return 0

    # Report-only mode
    if not rules:
        _log("No rules loaded; report may be empty.")
    if content.strip().startswith("<?xml") or content.strip().startswith("<"):
        applied = apply_rules_to_xml(content, rules)
    else:
        applied = apply_rules_to_text(content, rules)

    report = build_report(applied, defaults, args.input, args.skill)
    out_content = json.dumps(report, indent=2) if args.format == "json" else _report_text(report)
    if args.out == "-":
        print(out_content)
    else:
        try:
            with open(args.out, "w", encoding="utf-8") as f:
                f.write(out_content)
        except OSError as e:
            _log(f"Cannot write output: {e}")
            return 1
    return 0


def _report_text(report: Dict[str, Any]) -> str:
    """Simple text summary of the report."""
    lines = ["Alfresco → jBPM conversion report", "=" * 40]
    conv = report.get("conversion_report", {})
    for item in conv.get("applied_rules", []):
        lines.append(f"  [{item.get('rule_id', '?')}] {item.get('description', '')}")
        if item.get("jbpm_element"):
            lines.append(f"    → {item['jbpm_element']}")
        if item.get("jbpm_mapping"):
            lines.append(f"    → {item['jbpm_mapping']}")
    lines.append("")
    lines.append(f"Rules applied: {conv.get('rules_count', 0)}")
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
