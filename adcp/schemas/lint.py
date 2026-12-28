#!/usr/bin/env python3
"""Compare hand-written Go types in adcp/ against their JSON schema counterparts.

For each entry in generate.py's KNOWN_TYPES that corresponds to a schema listed
in CORE_SCHEMAS / TOOL_SCHEMAS / WEBHOOK_SCHEMAS (or an inline item in a tool
response), parse the matching Go struct's json tags and diff them against the
schema's `properties` keys. Exits non-zero if any drift is detected.

Usage:
    python3 lint.py                 # human-readable report
    python3 lint.py --json          # machine-readable report
    python3 lint.py --strict        # exit non-zero on ANY drift
    python3 lint.py --allow-missing # treat missing-in-schema-dir as non-fatal

CI wiring:
    cd adcp/schemas && ./download.sh && python3 lint.py --strict
"""

import argparse
import json
import re
import sys
from collections import OrderedDict
from pathlib import Path

# Reuse config from generate.py — single source of truth for the skip list
# and schema registries. sys.path manipulation keeps this file standalone
# without forcing generate.py to become an importable module.
SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import generate as gen  # noqa: E402

ADCP_DIR = SCRIPT_DIR.parent
SCHEMA_RESOLUTION_ERRORS = gen.SCHEMA_RESOLUTION_ERRORS
GO_SOURCE_FILES = [
    ADCP_DIR / 'types.go',
    ADCP_DIR / 'inputs.go',
    ADCP_DIR / 'errors.go',
    ADCP_DIR / 'responses.go',
    ADCP_DIR / 'governance_types.go',
    ADCP_DIR / 'testcontroller.go',
    ADCP_DIR / 'seller.go',
]

# Wire-visible JSON properties implemented by custom MarshalJSON/UnmarshalJSON
# rather than direct struct tags.
CUSTOM_WIRE_FIELDS = {
    'CheckGovernanceCondition': {'required_value'},
}

# Types we deliberately do not diff against a named schema file:
#   - oneOf union flatteners (Go can't express oneOf natively)
#   - error/helper types that carry no schema
#   - testcontroller types with no schema
#   - response-builder "types" that are actually functions
#   - inline item shapes whose schema is nested under a tool response
EXEMPT = {
    # oneOf union flatteners
    'BrandReference', 'AccountReference', 'ActivationKey', 'SignalID',
    # errors + helpers
    'Error', 'ErrorOptions',
    # testcontroller (no schema)
    'TestControllerStore', 'StateTransition', 'SimulateDeliveryParams',
    'ReportedSpend', 'SimulateBudgetParams', 'SimulationResult',
    'TestControllerError',
    # inputs (agent-specific helpers, schemas are inline in request schemas)
    'EmptyInput', 'AccountInput', 'GovernanceAccountInput',
    'CreativeInput', 'CatalogInput', 'EventSourceInput', 'DestinationInput',
    'CreativeFilters', 'SignalFilters',
    # response builders (funcs, not structs — KNOWN_TYPES collision guard)
    'SyncCreativesResponse', 'SyncAccountsResponse', 'GovernanceResponse',
    'ListCreativesResponse', 'PreviewCreativeResponse', 'BuildCreativeResponse',
    'CreativeFormatsResponse', 'SignalsResponse', 'ActivateSignalResponse',
    'SyncCatalogsResponse', 'SyncEventSourcesResponse', 'LogEventResponse',
    'PerformanceFeedbackResponse',
    # plan types — inline nested in sync-plans-request.json, generator cannot descend
    'Plan', 'PlanBudget', 'PlanBudgetAllocation', 'PlanFlight',
    'PlanChannels', 'PlanChannelMixTarget', 'PlanDelegation',
    'PlanDelegationBudget', 'PlanPortfolio', 'PlanPortfolioBudgetCap',
    'HumanOverride',
    # sync-response inline items (schemas live inside tool response schemas)
    'AccountResult', 'AccountSetup', 'CreativeResult', 'CatalogResult',
    'EventSourceResult', 'LogEventResult', 'GovernanceResult',
    'GovernanceAccount', 'GovernanceAgent', 'CreativeListItem',
    'MediaBuyListItem', 'MediaBuyData', 'MediaBuyHistoryEntry',
    'PackageStatus', 'PackageCreativeApproval', 'PackageSnapshot',
    'SyncCreativeAssignment', 'DeliveryTotals', 'DeliveryData',
    'ReportingPeriod', 'PreviewResult', 'Preview',
    'PreviewRender', 'BuildCreativeResult', 'ProductsData',
    'CheckGovernanceCondition',
    # collection response wrappers — responses with embedded payload
    'CreateCollectionListResponse', 'GetCollectionListResponse',
    'UpdateCollectionListResponse', 'DeleteCollectionListResponse',
    'ListCollectionListsResponse',
    # collection list structural types (hand-shaped, separate review)
    'CollectionList', 'CollectionListFilters', 'BaseCollectionSource',
    'DistributionID', 'ResolvedCollection', 'CollectionPagination',
    # governance Plan's DataSubjectContestation is also inline
    'DataSubjectContestation',
    # nested shapes embedded inside other schemas — no top-level schema file
    'BillingMeasurement',  # nested in measurement-terms.json
    'MakegoodPolicy',      # nested in measurement-terms.json
    'CancellationFee',     # nested in cancellation-policy.json
    # Render / AssetSlot intentionally deferred to the format.json rework task
    'Render', 'AssetSlot',
    # PublisherPropertySelector is a hand-flattened oneOf; publisher-property-
    # selector.json is a oneOf of three variants and has no top-level properties.
    'PublisherPropertySelector',
    # OptimizationGoal is hand-flattened from a oneOf and preserves unknown
    # top-level keys for replacement-update round trips.
    'OptimizationGoal',
}

# Map hand-written Go type name → schema path (relative to schemas/).
# For types whose Go name doesn't match schema filename-derived PascalCase,
# this table declares the pairing explicitly. Types with no standalone schema
# file (nested shapes, dead code) belong in EXEMPT, not here — None entries
# were removed because they never reach path resolution.
EXPLICIT_SCHEMA = gen.HAND_WRITTEN_SCHEMA_SPECS

# STRUCT_RE assumes gofmt layout (closing `}` at column 0) and top-level
# struct declarations only. Anonymous struct fields that close at column 0
# would truncate the match — not currently produced by gofmt, so this holds
# for the adcp package.
STRUCT_RE = re.compile(
    r'^type\s+(\w+)\s+struct\s*\{(.*?)^\}',
    re.MULTILINE | re.DOTALL,
)
# Captures (go_name, go_type, json_name, omitempty_modifier). The omitempty
# group is truthy when the tag ends in `,omitempty` (or any variant such as
# `,string,omitempty`) — driven by lookahead to avoid over-matching.
FIELD_LINE_RE = re.compile(
    r'^\s*(\w+)\s+([^\s`]+(?:\s+[^\s`]+)*?)\s+'
    r'`json:"([^",]+)((?:,[^"]*)?)"`',
    re.MULTILINE,
)
CUSTOM_JSON_METHOD_RE = re.compile(
    r'^func\s*\(\s*(?:\w+\s+)?\*?(\w+)\s*\)\s*'
    r'(MarshalJSON|UnmarshalJSON)\s*\(',
    re.MULTILINE,
)


def _has_omitempty(tag_modifier):
    """True if a captured tag modifier ('' or ',omitempty' or ',string,omitempty')
    contains the omitempty option."""
    return ',omitempty' in (tag_modifier or '')


def parse_go_structs():
    """Return {type_name: [(go_field_name, go_type, json_tag, omitempty), ...]}
    for every top-level hand-written struct in adcp/. Embedded fields (no tag)
    are skipped — they'd need tag-chasing into the embedded type, and nothing
    in adcp/ currently uses embedding. If that changes, add embedded-field
    handling here."""
    structs = {}
    for path in GO_SOURCE_FILES:
        if not path.exists():
            continue
        src = path.read_text()
        for m in STRUCT_RE.finditer(src):
            name = m.group(1)
            body = m.group(2)
            fields = []
            for fm in FIELD_LINE_RE.finditer(body):
                if fm.group(3) == '-':
                    continue
                fields.append((
                    fm.group(1),
                    fm.group(2).strip(),
                    fm.group(3),
                    _has_omitempty(fm.group(4)),
                ))
            structs[name] = fields
    return structs


def parse_custom_json_methods():
    """Return {type_name: {MarshalJSON, UnmarshalJSON}} for scanned Go files."""
    methods = {}
    for path in GO_SOURCE_FILES:
        if not path.exists():
            continue
        src = path.read_text()
        for m in CUSTOM_JSON_METHOD_RE.finditer(src):
            methods.setdefault(m.group(1), set()).add(m.group(2))
    return methods


def validate_custom_wire_fields(go_structs, custom_json_methods):
    """Require every custom wire-field allowance to have custom JSON methods.

    CUSTOM_WIRE_FIELDS exists for fields that are deliberately wire-visible
    through MarshalJSON/UnmarshalJSON while staying hidden from direct struct
    tags. If those methods disappear, the allowance would otherwise keep
    suppressing schema drift.
    """
    reports = []
    required_methods = {'MarshalJSON', 'UnmarshalJSON'}
    for type_name, fields in sorted(CUSTOM_WIRE_FIELDS.items()):
        report = {
            'type': type_name,
            'fields': sorted(fields),
        }
        if type_name not in go_structs:
            reports.append({
                **report,
                'error': 'custom wire fields declared for unknown Go type',
            })
            continue
        missing = sorted(required_methods - custom_json_methods.get(type_name, set()))
        if missing:
            reports.append({
                **report,
                'missing_methods': missing,
                'error': 'custom wire fields require custom JSON methods',
            })
    return reports


def load_schema(path):
    with open(path) as f:
        return json.load(f, object_pairs_hook=OrderedDict)


def json_pointer_get(doc, pointer):
    """Resolve a JSON Pointer fragment against a decoded JSON document."""
    if pointer in ('', None):
        return doc
    if not pointer.startswith('/'):
        raise ValueError(f'unsupported JSON pointer: {pointer}')
    node = doc
    for raw_part in pointer.split('/')[1:]:
        part = raw_part.replace('~1', '/').replace('~0', '~')
        if isinstance(node, list):
            node = node[int(part)]
        else:
            node = node[part]
    return node


def load_schema_spec(spec):
    """Load `path.json` or `path.json#/json/pointer` relative to schemas/."""
    path_part, _, pointer = spec.partition('#')
    schema = load_schema(SCRIPT_DIR / path_part)
    if pointer:
        return json_pointer_get(schema, pointer)
    return schema


def _resolve_ref(ref):
    """Load a schema referenced by $ref. Only supports local refs of the form
    /schemas/{version}/{path}.json — the only form actually used in-bundle.
    Contained entirely within SCRIPT_DIR to defeat any `../` escape a crafted
    ref could attempt."""
    if not isinstance(ref, str):
        return None
    m = re.match(r'^/schemas/[^/]+/(.+\.json)(#.*)?$', ref)
    if not m:
        return None
    rel = m.group(1)
    fragment = m.group(2) or ''
    path = (SCRIPT_DIR / rel).resolve()
    root = SCRIPT_DIR.resolve()
    if root != path and root not in path.parents:
        return None
    if not path.exists():
        return None
    try:
        schema = load_schema(path)
        if fragment:
            return json_pointer_get(schema, fragment[1:])
        return schema
    except SCHEMA_RESOLUTION_ERRORS:
        return None


def schema_property_set(schema, _visited=None):
    """Return the set of property names the schema declares. For oneOf/anyOf/
    allOf schemas, returns the UNION of variant properties — matches how Go
    code flattens unions into a single struct whose fields cover every variant.
    `_visited` tracks $refs already expanded to prevent cycles."""
    if _visited is None:
        _visited = set()
    props = set()
    ref = schema.get('$ref')
    if ref and ref not in _visited:
        _visited.add(ref)
        ref_schema = _resolve_ref(ref)
        if ref_schema:
            props.update(schema_property_set(ref_schema, _visited))
    if 'properties' in schema:
        props.update(schema['properties'].keys())
    for key in ('allOf', 'anyOf', 'oneOf'):
        for branch in schema.get(key, []):
            if not isinstance(branch, dict):
                continue
            if 'properties' in branch:
                props.update(branch['properties'].keys())
            ref = branch.get('$ref')
            if ref and ref not in _visited:
                _visited.add(ref)
                ref_schema = _resolve_ref(ref)
                if ref_schema:
                    props.update(schema_property_set(ref_schema, _visited))
    return props


def schema_is_oneof_only(schema):
    """True if the schema is a pure oneOf with no direct `properties` and no
    other composition, and none of the oneOf branches declare properties.
    Such schemas cannot be diffed at the property-name level."""
    if 'properties' in schema or 'allOf' in schema or 'anyOf' in schema:
        return False
    if 'oneOf' not in schema:
        return False
    # A pure oneOf with inline-object variants is still diffable: the variant
    # properties collectively form the union-flattened field set. Only skip if
    # no variant declares any properties.
    for branch in schema['oneOf']:
        if isinstance(branch, dict) and ('properties' in branch or '$ref' in branch):
            return False
    return True


def schema_required_set(schema):
    req = set(schema.get('required', []))
    for branch in schema.get('allOf', []):
        if isinstance(branch, dict):
            ref = branch.get('$ref')
            if ref:
                ref_schema = _resolve_ref(ref)
                if ref_schema:
                    req.update(schema_required_set(ref_schema))
            req.update(branch.get('required', []))
    return req


def validate_inline_schema_specs():
    """Smoke-test generated inline schema pointers so pointer drift fails in CI."""
    reports = []
    for type_name, schema_spec in gen.INLINE_SCHEMA_TYPES.items():
        path_part = schema_spec.split('#', 1)[0]
        schema_path = SCRIPT_DIR / path_part
        if not schema_path.exists():
            reports.append({
                'type': type_name,
                'schema': schema_spec,
                'error': f'schema not found: {schema_path}',
            })
            continue
        try:
            schema = load_schema_spec(schema_spec)
        except SCHEMA_RESOLUTION_ERRORS as e:
            reports.append({
                'type': type_name,
                'schema': schema_spec,
                'error': f'could not resolve schema pointer: {e}',
            })
            continue
        if not schema_property_set(schema):
            reports.append({
                'type': type_name,
                'schema': schema_spec,
                'error': 'schema pointer resolved but declares no properties',
            })
    return reports


def schema_is_closed_inline(schema):
    if not isinstance(schema, dict):
        return False
    if schema.get('additionalProperties') is False:
        return True
    branches = schema.get('oneOf') or []
    if branches:
        return all(schema_is_closed_inline(branch) for branch in branches)
    return False


def validate_inline_additional_properties_policies():
    """Verify inline helper closure policies match their schemas.

    Generated inline structs preserve only authored fields. A helper registered
    as closed must stay backed by `additionalProperties: false`; helpers backed
    by open schemas must be explicitly listed as open so the data-dropping risk
    is visible during review.
    """
    reports = []
    inline_types = set(gen.INLINE_SCHEMA_TYPES)
    closed_types = set(gen.CLOSED_INLINE_SCHEMA_TYPES)
    open_types = set(gen.OPEN_INLINE_SCHEMA_TYPES)
    overlap = closed_types & open_types
    for type_name in sorted(overlap):
        reports.append({
            'type': type_name,
            'schema': gen.INLINE_SCHEMA_TYPES.get(type_name, '?'),
            'error': 'inline type is listed as both closed and open',
            'remediation': (
                'keep the type only in CLOSED_INLINE_SCHEMA_TYPES if the schema '
                'is closed, or only in OPEN_INLINE_SCHEMA_TYPES if unknown '
                'properties are intentionally accepted by the schema'
            ),
        })

    known_policy = closed_types | open_types
    for type_name in sorted(inline_types - known_policy):
        reports.append({
            'type': type_name,
            'schema': gen.INLINE_SCHEMA_TYPES[type_name],
            'error': 'inline type is missing an additionalProperties policy',
            'remediation': (
                'add the type to CLOSED_INLINE_SCHEMA_TYPES when the schema has '
                'additionalProperties:false; otherwise add it to '
                'OPEN_INLINE_SCHEMA_TYPES and confirm unknown-field dropping is '
                'acceptable for this helper'
            ),
        })
    for type_name in sorted(known_policy - inline_types):
        reports.append({
            'type': type_name,
            'schema': '?',
            'error': 'inline additionalProperties policy references unknown type',
            'remediation': (
                'remove the stale policy entry or restore the matching '
                'INLINE_SCHEMA_TYPES registration'
            ),
        })

    for type_name in sorted(inline_types & (closed_types | open_types)):
        schema_spec = gen.INLINE_SCHEMA_TYPES[type_name]
        path_part = schema_spec.split('#', 1)[0]
        schema_path = SCRIPT_DIR / path_part
        if not schema_path.exists():
            reports.append({
                'type': type_name,
                'schema': schema_spec,
                'error': f'schema not found: {schema_path}',
                'remediation': 'download schemas before running strict lint',
            })
            continue
        try:
            schema = load_schema_spec(schema_spec)
        except SCHEMA_RESOLUTION_ERRORS as e:
            reports.append({
                'type': type_name,
                'schema': schema_spec,
                'error': f'could not resolve schema pointer: {e}',
                'remediation': 'update or remove the stale inline schema pointer',
            })
            continue
        is_closed = type_name in closed_types
        schema_is_closed = schema_is_closed_inline(schema)
        if is_closed and not schema_is_closed:
            reports.append({
                'type': type_name,
                'schema': schema_spec,
                'error': 'closed inline type schema is not closed to additional properties',
                'remediation': (
                    'if the schema intentionally became open, move the type to '
                    'OPEN_INLINE_SCHEMA_TYPES and review unknown-field dropping; '
                    'otherwise fix the schema or stop generating this helper as '
                    'a plain struct'
                ),
            })
        if not is_closed and schema_is_closed:
            reports.append({
                'type': type_name,
                'schema': schema_spec,
                'error': 'open inline type schema is closed to additional properties',
                'remediation': (
                    'move the type to CLOSED_INLINE_SCHEMA_TYPES so future '
                    'schema relaxation is caught, or confirm why this closed '
                    'schema still needs an open policy'
                ),
            })
    return reports


def validate_shared_inline_overrides():
    """Verify shared inline helper types still match each reused schema shape."""
    reports = []
    for type_name, schema_specs in gen.SHARED_INLINE_OVERRIDES.items():
        loaded = []
        error_count = len(reports)
        for schema_spec in schema_specs:
            path_part = schema_spec.split('#', 1)[0]
            schema_path = SCRIPT_DIR / path_part
            if not schema_path.exists():
                reports.append({
                    'type': type_name,
                    'schema': schema_spec,
                    'error': f'schema not found: {schema_path}',
                })
                continue
            try:
                schema = load_schema_spec(schema_spec)
            except SCHEMA_RESOLUTION_ERRORS as e:
                reports.append({
                    'type': type_name,
                    'schema': schema_spec,
                    'error': f'could not resolve schema pointer: {e}',
                })
                continue
            loaded.append((schema_spec, schema_property_set(schema)))
        if len(reports) != error_count or len(loaded) != len(schema_specs):
            continue

        anchor_spec, anchor_props = loaded[0]
        for schema_spec, props in loaded[1:]:
            if props == anchor_props:
                continue
            reports.append({
                'type': type_name,
                'schema': schema_spec,
                'anchor_schema': anchor_spec,
                'missing': sorted(anchor_props - props),
                'extra': sorted(props - anchor_props),
                'error': 'shared inline override schema properties differ',
            })
    return reports


def validate_cross_type_inline_hints():
    """Verify inline hints that reuse another type stay schema-equivalent."""
    reports = []
    entries = {
        entry['name']: entry
        for entry in gen.generated_schema_entries()
        if entry['kind'] == 'struct'
    }
    for hint_key, target_type in gen.CROSS_TYPE_INLINE_HINTS.items():
        source_type, json_name = hint_key
        actual_hint = gen.INLINE_TYPE_HINTS.get(hint_key)
        base_actual_hint = (
            actual_hint[1:]
            if actual_hint and actual_hint.startswith('*')
            else actual_hint
        )
        if base_actual_hint != target_type:
            reports.append({
                'type': source_type,
                'json': json_name,
                'target_type': target_type,
                'actual_hint': actual_hint,
                'error': 'cross-type inline hint does not match INLINE_TYPE_HINTS',
            })
            continue

        source_entry = entries.get(source_type)
        target_entry = entries.get(target_type)
        if source_entry is None:
            reports.append({
                'type': source_type,
                'json': json_name,
                'target_type': target_type,
                'error': 'cross-type inline hint source type not generated',
            })
            continue
        if target_entry is None:
            reports.append({
                'type': source_type,
                'json': json_name,
                'target_type': target_type,
                'schema': source_entry['schema'],
                'error': 'cross-type inline hint target type not generated',
            })
            continue

        source_props = gen.schema_properties(source_entry['schema_obj'])
        prop = source_props.get(json_name)
        if not isinstance(prop, dict):
            reports.append({
                'type': source_type,
                'json': json_name,
                'target_type': target_type,
                'schema': source_entry['schema'],
                'target_schema': target_entry['schema'],
                'error': 'cross-type inline hint source field not found',
            })
            continue
        if prop.get('type') == 'array' and isinstance(prop.get('items'), dict):
            prop = prop['items']

        source_shape = schema_property_set(prop)
        target_shape = schema_property_set(target_entry['schema_obj'])
        source_required = schema_required_set(prop)
        target_required = schema_required_set(target_entry['schema_obj'])
        if source_shape == target_shape and source_required == target_required:
            continue
        reports.append({
            'type': source_type,
            'json': json_name,
            'target_type': target_type,
            'schema': source_entry['schema'],
            'target_schema': target_entry['schema'],
            'missing': sorted(target_shape - source_shape),
            'extra': sorted(source_shape - target_shape),
            'required_missing': sorted(target_required - source_required),
            'required_extra': sorted(source_required - target_required),
            'error': 'cross-type inline hint schema shape differs',
        })
    return reports


def validate_hand_written_inline_schema_specs(go_structs):
    """Diff hand-written inline structs against their owning schema pointers."""
    reports = []
    for type_name, schema_specs in gen.HAND_WRITTEN_INLINE_SCHEMA_SPECS.items():
        go_fields = go_structs.get(type_name)
        if go_fields is None:
            reports.append({
                'type': type_name,
                'error': 'hand-written inline type not found in scanned Go sources',
            })
            continue
        for schema_spec in schema_specs:
            drift = diff_type(type_name, go_fields, schema_spec)
            if drift:
                reports.append(drift)
    return reports


def validate_hand_written_inline_schema_divergence():
    """Report schema-side drift among pointers sharing one hand-written type."""
    reports = []
    for type_name, schema_specs in gen.HAND_WRITTEN_INLINE_SCHEMA_SPECS.items():
        loaded = []
        error_count = len(reports)
        for schema_spec in schema_specs:
            path_part = schema_spec.split('#', 1)[0]
            schema_path = SCRIPT_DIR / path_part
            if not schema_path.exists():
                reports.append({
                    'type': type_name,
                    'schema': schema_spec,
                    'error': f'schema not found: {schema_path}',
                })
                continue
            try:
                schema = load_schema_spec(schema_spec)
            except SCHEMA_RESOLUTION_ERRORS as e:
                reports.append({
                    'type': type_name,
                    'schema': schema_spec,
                    'error': f'could not resolve schema pointer: {e}',
                })
                continue
            loaded.append((
                schema_spec,
                schema_property_set(schema),
                schema_required_set(schema),
            ))
        if len(reports) != error_count or len(loaded) != len(schema_specs):
            continue
        if len(loaded) < 2:
            continue

        anchor_spec, anchor_props, anchor_required = loaded[0]
        for schema_spec, props, required in loaded[1:]:
            if props == anchor_props and required == anchor_required:
                continue
            reports.append({
                'type': type_name,
                'schema': schema_spec,
                'anchor_schema': anchor_spec,
                'missing': sorted(anchor_props - props),
                'extra': sorted(props - anchor_props),
                'required_missing': sorted(anchor_required - required),
                'required_extra': sorted(required - anchor_required),
                'error': 'hand-written inline schema shape differs',
            })
    return reports


def validate_union_schema_specs():
    """Smoke-test generated union schema pointers and shared-helper equivalence."""
    reports = []
    for type_name, schema_specs in gen.UNION_SCHEMA_TYPES.items():
        if isinstance(schema_specs, str):
            schema_specs = (schema_specs,)
        loaded = []
        error_count = len(reports)
        for schema_spec in schema_specs:
            path_part = schema_spec.split('#', 1)[0]
            schema_path = SCRIPT_DIR / path_part
            if not schema_path.exists():
                reports.append({
                    'type': type_name,
                    'schema': schema_spec,
                    'error': f'schema not found: {schema_path}',
                })
                continue
            try:
                loaded.append((schema_spec, load_schema_spec(schema_spec)))
            except SCHEMA_RESOLUTION_ERRORS as e:
                reports.append({
                    'type': type_name,
                    'schema': schema_spec,
                    'error': f'could not resolve schema pointer: {e}',
                })
        if len(reports) != error_count or len(loaded) != len(schema_specs):
            continue
        elem_types = {gen.scalar_union_go_type(schema) for _, schema in loaded}
        if len(elem_types) != 1 or None in elem_types:
            reports.append({
                'type': type_name,
                'schema': ', '.join(schema_specs),
                'error': 'schemas are not equivalent scalar-or-array unions',
            })
            continue
        empty_constraints = {gen.schema_accepts_empty_array(schema) for _, schema in loaded}
        if len(empty_constraints) != 1:
            reports.append({
                'type': type_name,
                'schema': ', '.join(schema_specs),
                'error': 'array minItems constraints differ',
            })
    return reports


OPTIONAL_NUMERIC_OMISSION_HINTS = (
    'default:',
    'defaults to',
    'default is',
    'if omitted',
    'omit for',
    'omit to',
    'when omitted',
    'if present',
    'when present',
    'when provided',
    'if provided',
    'required when',
    'populated when',
    'when specified',
    'optional override',
)

OPTIONAL_NUMERIC_SCALAR_OK = {
    # Prefer changing optional numeric fields to *int/*float64 when omission and
    # explicit zero have different wire semantics, especially request fields
    # with defaults or schema descriptions that say "if omitted" / "when
    # provided". Add a waiver only after confirming zero is invalid or
    # semantically identical to omission, and include the protocol rationale in
    # the reason string.
    # (type_name, json_name): reason
}


def numeric_zero_invalid(prop):
    """Return True when schema constraints reject an explicit numeric zero."""
    minimum = prop.get('minimum')
    if minimum is not None:
        try:
            if float(minimum) > 0:
                return True
        except (TypeError, ValueError):
            pass

    exclusive_minimum = prop.get('exclusiveMinimum')
    if exclusive_minimum is True:
        try:
            return float(prop.get('minimum', 0)) >= 0
        except (TypeError, ValueError):
            return True
    if (
        exclusive_minimum is not False and
        isinstance(exclusive_minimum, (int, float))
    ):
        if float(exclusive_minimum) >= 0:
            return True

    enum = prop.get('enum')
    if enum is not None and 0 not in enum and 0.0 not in enum:
        return True

    return False


def numeric_omission_is_semantically_distinct(prop):
    """Heuristic for optional numerics where omission means more than zero."""
    if 'default' in prop:
        try:
            return float(prop['default']) != 0
        except (TypeError, ValueError):
            return True

    description = (prop.get('description') or '').lower()
    return any(hint in description for hint in OPTIONAL_NUMERIC_OMISSION_HINTS)


def optional_numeric_pointer_candidate(json_name, prop, required_set):
    if json_name in required_set:
        return False
    if prop.get('type') not in ('integer', 'number'):
        return False
    return (
        not numeric_zero_invalid(prop) and
        numeric_omission_is_semantically_distinct(prop)
    )


def optional_bool_pointer_candidate(json_name, prop, required_set):
    """Return True when an optional boolean must preserve explicit false."""
    if json_name in required_set:
        return False
    return prop.get('type') == 'boolean'


def optional_bool_pointer_reports(go_structs):
    """Find optional boolean fields that need pointers to preserve false."""
    reports = []

    for entry in gen.generated_schema_entries():
        if entry['kind'] != 'struct':
            continue
        props = gen.schema_properties(entry['schema_obj'])
        required_set = gen.schema_required_names(entry['schema_obj'])
        for json_name, prop in props.items():
            if not isinstance(prop, dict):
                continue
            if not optional_bool_pointer_candidate(json_name, prop, required_set):
                continue
            go_type, _ = gen.field_go_type_info(
                entry['name'], json_name, prop, required_set,
            )
            # Generated optional booleans should already be pointers; this branch
            # catches generator regressions before they reach types_gen.go.
            if go_type == 'bool':
                reports.append({
                    'owner': 'generated',
                    'type': entry['name'],
                    'schema': entry['schema'],
                    'json': json_name,
                    'go_type': go_type,
                    'description': prop.get('description', ''),
                })

    for type_name, go_fields in sorted(go_structs.items()):
        schema_spec = resolve_schema_spec(type_name)
        if schema_spec is None:
            continue
        try:
            schema = load_schema_spec(schema_spec)
        except SCHEMA_RESOLUTION_ERRORS:
            continue
        props = gen.schema_properties(schema)
        required_set = gen.schema_required_names(schema)
        fields_by_json = {tag: go_type for _, go_type, tag, _ in go_fields}
        for json_name, prop in props.items():
            if not isinstance(prop, dict):
                continue
            if not optional_bool_pointer_candidate(json_name, prop, required_set):
                continue
            go_type = fields_by_json.get(json_name)
            if go_type == 'bool':
                reports.append({
                    'owner': 'hand-written',
                    'type': type_name,
                    'schema': schema_spec,
                    'json': json_name,
                    'go_type': go_type,
                    'description': prop.get('description', ''),
                })

    return reports


def optional_numeric_pointer_reports(go_structs):
    """Find optional numeric fields that need pointers to preserve omission."""
    reports = []

    for entry in gen.generated_schema_entries():
        if entry['kind'] != 'struct':
            continue
        props = gen.schema_properties(entry['schema_obj'])
        required_set = gen.schema_required_names(entry['schema_obj'])
        for json_name, prop in props.items():
            if not isinstance(prop, dict):
                continue
            if not optional_numeric_pointer_candidate(json_name, prop, required_set):
                continue
            go_type, _ = gen.field_go_type_info(
                entry['name'], json_name, prop, required_set,
            )
            if go_type in ('int', 'float64') and (
                entry['name'], json_name,
            ) not in OPTIONAL_NUMERIC_SCALAR_OK:
                reports.append({
                    'owner': 'generated',
                    'type': entry['name'],
                    'schema': entry['schema'],
                    'json': json_name,
                    'go_type': go_type,
                    'description': prop.get('description', ''),
                })

    for type_name, go_fields in sorted(go_structs.items()):
        schema_spec = resolve_schema_spec(type_name)
        if schema_spec is None:
            continue
        try:
            schema = load_schema_spec(schema_spec)
        except SCHEMA_RESOLUTION_ERRORS:
            continue
        props = gen.schema_properties(schema)
        required_set = gen.schema_required_names(schema)
        fields_by_json = {tag: go_type for _, go_type, tag, _ in go_fields}
        for json_name, prop in props.items():
            if not isinstance(prop, dict):
                continue
            if not optional_numeric_pointer_candidate(json_name, prop, required_set):
                continue
            go_type = fields_by_json.get(json_name)
            if go_type in ('int', 'float64') and (
                type_name, json_name,
            ) not in OPTIONAL_NUMERIC_SCALAR_OK:
                reports.append({
                    'owner': 'hand-written',
                    'type': type_name,
                    'schema': schema_spec,
                    'json': json_name,
                    'go_type': go_type,
                    'description': prop.get('description', ''),
                })

    return reports


REQUIRED_STRING_SCALAR_OK = {
    # Prefer backing a required string field whose schema rejects "" with a
    # Validate() method that rejects "" (see adcp/validation.go). Do NOT
    # switch the field to *string: a nil pointer marshals as absent, which
    # violates the schema's `required` constraint. Add a waiver only after
    # confirming "" is actually acceptable for the field despite the schema
    # constraint, and include the protocol rationale in the reason string.
    # (type_name, json_name): reason
    #
    # The eight entries below are the rule's initial findings on pre-existing
    # hand-written types (surfaced by #271, tracked on #635): closed-enum discriminator fields and one
    # identifier field with no Validate() rejecting "" yet. They are waived
    # so the rule can land without breaking --strict on types it did not
    # change; each entry names its follow-up. Remove an entry when its
    # Validate() lands — the corpus test in lint_test.py pins this list.
    ('CollectionListRef', 'list_id'): (
        'pre-existing gap (#271): identifier field, no Validate() rejects "" yet; '
        'tracked on #635 for a Validate() follow-up'
    ),
    ('Duration', 'unit'): (
        'pre-existing gap (#271): closed-enum discriminator, no Validate() rejects '
        '"" yet; tracked on #635 for a Validate() follow-up'
    ),
    ('GovernanceFeature', 'type'): (
        'pre-existing gap (#271): closed-enum discriminator, no Validate() rejects '
        '"" yet; tracked on #635 for a Validate() follow-up'
    ),
    ('OptimizationGoalCostPerTarget', 'kind'): (
        'pre-existing gap (#271): closed-enum discriminator, no Validate() rejects '
        '"" yet; tracked on #635 for a Validate() follow-up'
    ),
    ('OptimizationGoalMaximizeValueTarget', 'kind'): (
        'pre-existing gap (#271): closed-enum discriminator, no Validate() rejects '
        '"" yet; tracked on #635 for a Validate() follow-up'
    ),
    ('OptimizationGoalPerAdSpendTarget', 'kind'): (
        'pre-existing gap (#271): closed-enum discriminator, no Validate() rejects '
        '"" yet; tracked on #635 for a Validate() follow-up'
    ),
    ('OptimizationGoalThresholdRateTarget', 'kind'): (
        'pre-existing gap (#271): closed-enum discriminator, no Validate() rejects '
        '"" yet; tracked on #635 for a Validate() follow-up'
    ),
    ('SITransport', 'type'): (
        'pre-existing gap (#271): closed-enum discriminator, no Validate() rejects '
        '"" yet; tracked on #635 for a Validate() follow-up'
    ),
}


def string_empty_invalid(prop):
    """Return True when schema constraints reject the empty string.

    Known gap: `minLength`/`enum`/`const` inside `anyOf` or `oneOf` branches
    is not inspected — matches the existing behavior of
    `numeric_zero_invalid`. `pattern` is not inspected either: deciding
    whether a pattern accepts "" requires evaluating it against "", which
    is deferred to a follow-up.
    """
    min_length = prop.get('minLength')
    if min_length is not None:
        try:
            if int(min_length) >= 1:
                return True
        except (TypeError, ValueError):
            pass

    enum = prop.get('enum')
    if enum is not None and '' not in enum:
        return True

    const = prop.get('const')
    if const is not None and const != '':
        return True

    return False


def required_string_zero_candidate(json_name, prop, required_set):
    """Return True when a required string field's Go zero value is invalid."""
    if json_name not in required_set:
        return False
    if prop.get('type') != 'string':
        return False
    return string_empty_invalid(prop)


def required_string_zero_violates_reports(go_structs):
    """Find required string fields whose Go zero value ("") is schema-invalid.

    The remediation is `string` backed by a Validate() that rejects "" —
    never *string, whose nil would omit a required field from the wire.

    Hand-written types only. The generator emits plain `string` for every
    required string field by design, so the generated corpus carries ~100
    such fields (discriminator enums such as Placement.kind among them)
    with no per-field Validate() remediation available in this lint;
    flagging them would be unactionable noise. Generator-side enforcement
    belongs with the generator and is tracked as a follow-up on #635.
    """
    reports = []

    for type_name, go_fields in sorted(go_structs.items()):
        schema_spec = resolve_schema_spec(type_name)
        if schema_spec is None:
            continue
        try:
            schema = load_schema_spec(schema_spec)
        except SCHEMA_RESOLUTION_ERRORS:
            continue
        props = gen.schema_properties(schema)
        required_set = gen.schema_required_names(schema)
        fields_by_json = {tag: go_type for _, go_type, tag, _ in go_fields}
        for json_name, prop in props.items():
            if not isinstance(prop, dict):
                continue
            if not required_string_zero_candidate(json_name, prop, required_set):
                continue
            go_type = fields_by_json.get(json_name)
            if go_type == 'string' and (
                type_name, json_name,
            ) not in REQUIRED_STRING_SCALAR_OK:
                reports.append({
                    'owner': 'hand-written',
                    'type': type_name,
                    'schema': schema_spec,
                    'json': json_name,
                    'go_type': go_type,
                    'description': prop.get('description', ''),
                })

    return reports


def resolve_schema_spec(type_name):
    """Return schema spec for `type_name`, or None."""
    if type_name in EXPLICIT_SCHEMA:
        return EXPLICIT_SCHEMA[type_name]
    # Otherwise, search the generate.py registries for a schema whose
    # filename-derived PascalCase matches.
    candidates = (
        gen.CORE_SCHEMAS + gen.SUPPORT_SCHEMAS +
        gen.TOOL_SCHEMAS + gen.WEBHOOK_SCHEMAS
    )
    for rel in candidates:
        stem = Path(rel).stem
        if gen.pascal_case(stem) == type_name:
            return rel
    return None


def diff_type(type_name, go_fields, schema_spec):
    """Compare a hand-written Go struct against its JSON schema. Returns a dict
    describing the drift, or None if clean."""
    path_part = schema_spec.split('#', 1)[0]
    schema_path = SCRIPT_DIR / path_part
    if not schema_path.exists():
        return {'type': type_name, 'error': f'schema not found: {schema_path}'}
    try:
        schema = load_schema_spec(schema_spec)
    except SCHEMA_RESOLUTION_ERRORS as e:
        return {
            'type': type_name,
            'schema': schema_spec,
            'error': f'could not resolve schema pointer: {e}',
        }
    if schema_is_oneof_only(schema):
        return None  # can't diff a pure oneOf with tag-level comparison
    schema_props = schema_property_set(schema)
    schema_required = schema_required_set(schema)
    if not schema_props:
        return None
    go_tags = {tag for _, _, tag, _ in go_fields}
    go_tags.update(CUSTOM_WIRE_FIELDS.get(type_name, set()))
    # A required field marked `omitempty` in Go is silently dropped from the
    # wire when the zero value is present — a distinct failure mode from
    # missing/extra fields, worth flagging separately so the fix is obvious.
    required_with_omitempty = sorted({
        tag for _, _, tag, omitempty in go_fields
        if omitempty and tag in schema_required
    })
    missing = sorted(schema_props - go_tags)
    extra = sorted(go_tags - schema_props)
    if not missing and not extra and not required_with_omitempty:
        return None
    return {
        'type': type_name,
        'schema': schema_spec,
        'missing_in_go': missing,
        'extra_in_go': extra,
        'required_with_omitempty': sorted(set(required_with_omitempty)),
    }


DRIFT_REMEDIATION = """
How to fix drift:
  - `missing in Go`: a field exists in the schema but not in the hand-written
    struct. Either add the field to types.go, or — if the whole struct is now
    schema-shaped — delete the hand-written version and remove the type name
    from KNOWN_TYPES in generate.py so the generator owns it.
  - `extra in Go`: a field exists in Go but not in the schema. Remove it from
    types.go, OR if the schema uses oneOf and the field belongs to a variant,
    add the type to EXEMPT in lint.py (oneOf-flattener case).
  - `required+omitempty`: the schema marks this field required but Go has
    `omitempty` in its tag. Drop `,omitempty` — Go will silently drop required
    fields from the wire when the zero value is present.
See adcp/schemas/generate.py's KNOWN_TYPES comment for criteria on hand-written
vs generator-owned types."""


def _assert_exempt_subset_known(go_structs):
    """Guard against config drift between lint.py's EXEMPT and generate.py's
    KNOWN_TYPES. Every EXEMPT entry that actually exists in Go source must also
    be in KNOWN_TYPES; otherwise the generator will emit a duplicate or the
    linter will silently skip a type that drifted. Emits warnings on stderr;
    does not fail the run."""
    missing = sorted(
        t for t in EXEMPT
        if t in go_structs and t not in gen.KNOWN_TYPES
    )
    if missing:
        print(
            'warning: lint.py EXEMPT contains types not in generate.py '
            f'KNOWN_TYPES: {", ".join(missing)}. Add them to KNOWN_TYPES so '
            'the generator does not try to emit duplicates.',
            file=sys.stderr,
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--json', action='store_true', help='emit JSON report')
    parser.add_argument('--strict', action='store_true',
                        help='exit non-zero on any drift or missing schema')
    parser.add_argument(
        '--allow-missing-schemas', action='store_true',
        help='do not fail when the schemas/ folder has not been downloaded',
    )
    args = parser.parse_args()

    # Confirm schemas are present; otherwise instruct the caller.
    if not (SCRIPT_DIR / 'core' / 'product.json').exists():
        msg = ('schemas not downloaded — run ./download.sh first '
               f'(in {SCRIPT_DIR}) [skipping lint]')
        if args.allow_missing_schemas:
            print(msg, file=sys.stderr)
            return 0
        print(msg, file=sys.stderr)
        return 2

    go_structs = parse_go_structs()
    custom_json_methods = parse_custom_json_methods()
    _assert_exempt_subset_known(go_structs)
    reports = []
    no_schema = []
    inline_schema_errors = validate_inline_schema_specs()
    inline_additional_properties_errors = validate_inline_additional_properties_policies()
    shared_inline_errors = validate_shared_inline_overrides()
    cross_type_inline_errors = validate_cross_type_inline_hints()
    union_schema_errors = validate_union_schema_specs()
    custom_wire_field_errors = validate_custom_wire_fields(
        go_structs,
        custom_json_methods,
    )
    optional_bool_reports = optional_bool_pointer_reports(go_structs)
    optional_numeric_reports = optional_numeric_pointer_reports(go_structs)
    required_string_reports = required_string_zero_violates_reports(go_structs)
    hand_written_inline_schema_divergence = validate_hand_written_inline_schema_divergence()
    hand_written_inline_reports = validate_hand_written_inline_schema_specs(go_structs)
    reports.extend(hand_written_inline_reports)

    for type_name in sorted(gen.KNOWN_TYPES):
        if type_name in EXEMPT:
            continue
        if type_name not in go_structs:
            # Type listed in KNOWN_TYPES but not found in hand-written sources —
            # either a stale entry or defined in a file we don't scan.
            continue
        schema_spec = resolve_schema_spec(type_name)
        if schema_spec is None:
            # No schema correspondent — these are candidates for deletion.
            no_schema.append(type_name)
            continue
        drift = diff_type(type_name, go_structs[type_name], schema_spec)
        if drift:
            reports.append(drift)

    if args.json:
        out = {
            'drift': reports,
            'hand_written_inline_drift': hand_written_inline_reports,
            'hand_written_inline_schema_divergence': hand_written_inline_schema_divergence,
            'no_schema_correspondent': no_schema,
            'inline_schema_errors': inline_schema_errors,
            'inline_additional_properties_errors': inline_additional_properties_errors,
            'shared_inline_errors': shared_inline_errors,
            'cross_type_inline_errors': cross_type_inline_errors,
            'union_schema_errors': union_schema_errors,
            'custom_wire_field_errors': custom_wire_field_errors,
            'optional_bool_pointer': optional_bool_reports,
            'optional_numeric_pointer': optional_numeric_reports,
            'required_string_zero': required_string_reports,
        }
        print(json.dumps(out, indent=2))
    else:
        if inline_schema_errors:
            print(f'Inline schema pointer errors in {len(inline_schema_errors)} type(s):')
            for r in inline_schema_errors:
                print()
                print(f'  {r["type"]}  ({r.get("schema", "?")})')
                print(f'    error: {r["error"]}')
            print()
        if inline_additional_properties_errors:
            print(
                'Inline additionalProperties policy errors in '
                f'{len(inline_additional_properties_errors)} type(s):'
            )
            for r in inline_additional_properties_errors:
                print()
                print(f'  {r["type"]}  ({r.get("schema", "?")})')
                print(f'    error: {r["error"]}')
                print(f'    fix:   {r["remediation"]}')
            print()
        if shared_inline_errors:
            print(f'Shared inline override errors in {len(shared_inline_errors)} type(s):')
            for r in shared_inline_errors:
                print()
                print(f'  {r["type"]}  ({r.get("schema", "?")})')
                print(f'    anchor: {r.get("anchor_schema", "?")}')
                print(f'    error:  {r["error"]}')
                if r.get('missing'):
                    print(f'    missing: {", ".join(r["missing"])}')
                if r.get('extra'):
                    print(f'    extra:   {", ".join(r["extra"])}')
            print()
        if cross_type_inline_errors:
            print(
                'Cross-type inline hint errors in '
                f'{len(cross_type_inline_errors)} type(s):'
            )
            for r in cross_type_inline_errors:
                print()
                print(
                    f'  {r["type"]}.{r.get("json", "?")}  '
                    f'({r.get("schema", "?")})'
                )
                print(f'    target: {r.get("target_type", "?")}')
                if r.get('target_schema'):
                    print(f'    target schema: {r["target_schema"]}')
                print(f'    error:  {r["error"]}')
                if r.get('actual_hint') is not None:
                    print(f'    actual hint: {r["actual_hint"]}')
                if r.get('missing'):
                    print(f'    missing: {", ".join(r["missing"])}')
                if r.get('extra'):
                    print(f'    extra:   {", ".join(r["extra"])}')
                if r.get('required_missing'):
                    print(
                        '    required missing: '
                        f'{", ".join(r["required_missing"])}'
                    )
                if r.get('required_extra'):
                    print(
                        '    required extra:   '
                        f'{", ".join(r["required_extra"])}'
                    )
            print()
        if hand_written_inline_schema_divergence:
            print(
                'Hand-written inline schema divergence in '
                f'{len(hand_written_inline_schema_divergence)} type(s):'
            )
            for r in hand_written_inline_schema_divergence:
                print()
                print(f'  {r["type"]}  ({r.get("schema", "?")})')
                print(f'    anchor: {r.get("anchor_schema", "?")}')
                print(f'    error:  {r["error"]}')
                if r.get('missing'):
                    print(f'    missing: {", ".join(r["missing"])}')
                if r.get('extra'):
                    print(f'    extra:   {", ".join(r["extra"])}')
                if r.get('required_missing'):
                    print(
                        '    required missing: '
                        f'{", ".join(r["required_missing"])}'
                    )
                if r.get('required_extra'):
                    print(
                        '    required extra:   '
                        f'{", ".join(r["required_extra"])}'
                    )
            print()
        if union_schema_errors:
            print(f'Union schema pointer errors in {len(union_schema_errors)} type(s):')
            for r in union_schema_errors:
                print()
                print(f'  {r["type"]}  ({r.get("schema", "?")})')
                print(f'    error: {r["error"]}')
            print()
        if custom_wire_field_errors:
            print(
                'Custom wire-field errors in '
                f'{len(custom_wire_field_errors)} type(s):'
            )
            for r in custom_wire_field_errors:
                print()
                print(f'  {r["type"]}')
                print(f'    fields: {", ".join(r["fields"])}')
                print(f'    error:  {r["error"]}')
                if r.get('missing_methods'):
                    print(f'    missing methods: {", ".join(r["missing_methods"])}')
            print()
        if optional_bool_reports:
            print(
                'Optional boolean pointer issues in '
                f'{len(optional_bool_reports)} field(s):'
            )
            for r in optional_bool_reports:
                print()
                print(f'  {r["type"]}.{r["json"]}  ({r["schema"]})')
                print(f'    owner:   {r["owner"]}')
                print(f'    Go type: {r["go_type"]}')
                print('    fix:     use *bool so explicit false survives omitempty')
            print()
        if optional_numeric_reports:
            print(
                'Optional numeric pointer issues in '
                f'{len(optional_numeric_reports)} field(s):'
            )
            for r in optional_numeric_reports:
                print()
                print(f'  {r["type"]}.{r["json"]}  ({r["schema"]})')
                print(f'    owner:   {r["owner"]}')
                print(f'    Go type: {r["go_type"]}')
                print('    fix:     use *int/*float64 or add an OPTIONAL_NUMERIC_SCALAR_OK waiver')
            print()
        if required_string_reports:
            print(
                'Required string zero-value issues in '
                f'{len(required_string_reports)} field(s):'
            )
            for r in required_string_reports:
                print()
                print(f'  {r["type"]}.{r["json"]}  ({r["schema"]})')
                print(f'    owner:   {r["owner"]}')
                print(f'    Go type: {r["go_type"]}')
                print('    fix:     keep string and reject "" in Validate() — do not use '
                      '*string, whose nil would omit a required field')
            print()
        if reports:
            print(f'Schema drift detected in {len(reports)} type(s):')
            for r in reports:
                print()
                print(f'  {r["type"]}  ({r.get("schema", "?")})')
                if r.get('error'):
                    print(f'    error: {r["error"]}')
                if r.get('missing_in_go'):
                    print(f'    missing in Go:       {", ".join(r["missing_in_go"])}')
                if r.get('extra_in_go'):
                    print(f'    extra in Go:         {", ".join(r["extra_in_go"])}')
                if r.get('required_with_omitempty'):
                    print(f'    required+omitempty:  {", ".join(r["required_with_omitempty"])}')
            print(DRIFT_REMEDIATION)
        else:
            print('No schema drift.')
        if no_schema:
            print()
            print('Types in KNOWN_TYPES with no schema correspondent '
                  '(candidates for deletion or EXEMPT):')
            for t in no_schema:
                print(f'  - {t}')

    has_problems = (
        bool(inline_schema_errors)
        or bool(inline_additional_properties_errors)
        or bool(shared_inline_errors)
        or bool(cross_type_inline_errors)
        or bool(hand_written_inline_schema_divergence)
        or bool(union_schema_errors)
        or bool(custom_wire_field_errors)
        or bool(optional_bool_reports)
        or bool(reports)
        or bool(optional_numeric_reports)
        or bool(required_string_reports)
        or (args.strict and bool(no_schema))
    )
    return 1 if (args.strict and has_problems) else 0


if __name__ == '__main__':
    sys.exit(main())
