#!/usr/bin/env python3
"""The request fields AdCP 3.3 adds to the tool request schemas, and what a 3.2
counterpart does when it receives one.

generate.py --request-version-guard writes adcp/v3/request_guard_gen.go from
this module. The Go side (request_guard.go) uses it to tell a caller, or a
seller serving a 3.2 pin, which fields of a request a 3.2 peer cannot know.

How the table is built:

* A property is "declared" by the schema node that lists it under `properties`,
  named `<file>#<json pointer>:<property>` (the pointer is empty for the file's
  root). Nodes are reached from each tool request schema through $ref, allOf,
  oneOf, anyOf, items, additionalProperties and patternProperties.
* request_properties_3_2_2.json holds every declared property reachable from a
  tool request in the AdCP 3.2.2 bundle. The 3.2.2 bundle is not downloaded in
  CI, so this file is committed. `--extract-request-baseline DIR` rewrites it
  from a 3.2.2 bundle in DIR.
* A property of the pinned bundle is new when none of the nodes that declare it
  at that path is in the baseline. Only the outermost new property of a path is
  listed: what sits below it is part of it.
* REQUEST_FIELD_CLASSES gives every new property a class and a reason. A new
  property without an entry fails generation, so a bundle bump cannot add a
  field without a decision.

The classes follow docs/reference/versioning.mdx, "What can change in a
release", rule 4: a minor never adds a field to a mutating request if an older
seller that ignores it would commit to something different.

* droppable: a 3.2 peer that ignores the field serves the same request. The
  field asks for extra response data, or labels or reads back what the rest of
  the request already says.
* refused: ignoring the field changes what the request does. It narrows or
  widens targeting, a filter, a constraint, a budget, delivery or a webhook
  contract, names an identity or relationship, or the schema says the seller
  must reject it.
"""

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASELINE_PATH = HERE / 'request_properties_3_2_2.json'
BASELINE_BUNDLE = '3.2.2'

DROPPABLE = 'droppable'
REFUSED = 'refused'

# Tool request schemas the table does not cover.
EXCLUDED_TOOL_SCHEMAS = {
    # The sandbox test controller takes whole responses as `params.result`, so
    # nearly every response property of 3.3 shows up as a request property.
    # It is a test harness, not a business request.
    'compliance/comply-test-controller-request.json',
}

_REMOVED_SCHEMA_VERSION = re.compile(r'/schemas/[^/]+/')

# "<file>:<property>" -> (class, reason). A key may name one declaring node,
# "<file>#<json pointer>:<property>", when a file declares the property twice
# and the two differ; the node's key wins over the file's.
REQUEST_FIELD_CLASSES = {
    # --- account ---
    'account/list-accounts-request.json:include_requests': (
        DROPPABLE, 'asks for extra response data (account_requests[]); the accounts returned are the same'),
    'account/list-accounts-request.json:request_ids': (
        DROPPABLE, 'selects rows of the extra account_requests[] section only; the accounts returned are the same'),
    'account/list-accounts-request.json:requests_pagination': (
        DROPPABLE, 'pages the extra account_requests[] section only; the accounts returned are the same'),
    # --- webhooks ---
    'core/push-notification-config.json:signing_profile': (
        REFUSED, 'names the webhook-signing profile of every delivery; ignoring it signs with the default scheme'),
    'core/notification-config.json:signing_profile': (
        REFUSED, 'names the webhook-signing profile of every delivery; ignoring it signs with the default scheme'),
    'core/reporting-webhook.json:signing_profile': (
        REFUSED, 'names the webhook-signing profile of every delivery; ignoring it signs with the default scheme'),
    'core/reporting-webhook.json:operation_id': (
        REFUSED, 'correlation id the seller must echo into every report; ignoring it breaks the buyer\'s correlation'),
    # --- targeting (spend, targeting and delivery change if it is ignored) ---
    'core/daypart-target.json:start_time': (
        REFUSED, 'targeting window; ignoring it serves outside the window'),
    'core/daypart-target.json:end_time': (
        REFUSED, 'targeting window; ignoring it serves outside the window'),
    'core/demographic-targeting-intent.json:gender': (
        REFUSED, 'gender targeting; ignoring it serves to every gender'),
    'core/targeting-input.json:collection_lists': (
        REFUSED, 'collection targeting; ignoring it serves outside the lists'),
    'core/targeting-input.json:collection_lists_exclude': (
        REFUSED, 'collection exclusion; ignoring it serves on excluded collections'),
    'core/targeting.json:collection_lists': (
        REFUSED, 'collection targeting; ignoring it serves outside the lists'),
    'core/targeting.json:collection_lists_exclude': (
        REFUSED, 'collection exclusion; ignoring it serves on excluded collections'),
    'core/targeting-input.json:geo_value_labels': (
        DROPPABLE, 'non-authoritative diagnostic labels for geo codes; the schema says they are not a targeting dimension'),
    'core/targeting.json:geo_value_labels': (
        DROPPABLE, 'non-authoritative diagnostic labels for geo codes; the schema says they are not a targeting dimension'),
    'core/geo-metro.json:value_labels': (
        DROPPABLE, 'non-authoritative diagnostic labels for metro codes; the schema says they must not resolve targeting'),
    'core/targeting.json:value_labels': (
        DROPPABLE, 'non-authoritative diagnostic labels for metro or place codes; the schema says they must not resolve targeting'),
    # --- discovery requirements and filters ---
    'core/media-buy-features.json:catalog_ingestion': (
        REFUSED, 'required_features filter; ignoring it returns products that do not meet it'),
    'core/media-buy-features.json:creative_start_policy': (
        REFUSED, 'required_features filter; ignoring it returns products that do not meet it'),
    'core/media-buy-features.json:supports_installment_property_breakdown': (
        REFUSED, 'required_features filter; ignoring it returns products that do not meet it'),
    'core/media-buy-features.json:supports_property_breakdown': (
        REFUSED, 'required_features filter; ignoring it returns products that do not meet it'),
    'core/targeting-overlay-requirements.json:collection_lists': (
        REFUSED, 'required_overlay_support filter; ignoring it returns products that cannot apply it'),
    'core/targeting-overlay-requirements.json:collection_lists_exclude': (
        REFUSED, 'required_overlay_support filter; ignoring it returns products that cannot apply it'),
    'core/targeting-overlay-requirements.json:gender': (
        REFUSED, 'required_overlay_support filter; ignoring it returns products that cannot apply it'),
    'core/targeting-overlay-requirements.json:time_granularity': (
        REFUSED, 'required_overlay_support filter; ignoring it returns products that cannot apply it'),
    'media-buy/product-discovery-criteria.json:product_ids_exclusive': (
        REFUSED, 'makes product_ids the whole product universe; ignoring it lets other products in'),
    'media-buy/outcome-target.json:vendor': (
        REFUSED, 'measurement vendor of the outcome target; ignoring it plans against another measure'),
    'media-buy/outcome-target.json:metric_id': (
        REFUSED, 'metric of the outcome target; ignoring it plans against another measure'),
    'media-buy/list-products-request.json:include_collections': (
        DROPPABLE, 'asks for extra response data (collections[]); the products returned are the same'),
    'media-buy/list-products-request.json:include_execution_readiness': (
        DROPPABLE, 'asks for extra response data (execution_readiness); the products returned are the same'),
    'media-buy/request-proposals-request.json:include_collections': (
        DROPPABLE, 'asks for extra response data (collections[]); the proposals returned are the same'),
    'media-buy/refine-proposals-request.json:include_collections': (
        DROPPABLE, 'asks for extra response data (collections[]); the proposals returned are the same'),
    'media-buy/proposal-refinement.json:installment_changes': (
        REFUSED, 'asks for specific installments; ignoring it refines a different proposal'),
    'media-buy/get-media-buys-request.json:predecessor_media_buy_id': (
        REFUSED, 'filter on the lineage of a buy; ignoring it lists every buy'),
    # --- buys ---
    'core/opportunity-context.json:later_proposals': (
        REFUSED, 'the buyer\'s consent to later proposals; ignoring it records no consent'),
    'media-buy/accept-proposal-request.json:predecessor_media_buy_id': (
        REFUSED, 'the buy this one succeeds; ignoring it creates the buy without its lineage'),
    'media-buy/accept-proposal-request.json:lineage_reason': (
        REFUSED, 'why this buy succeeds its predecessor; it is sent with predecessor_media_buy_id'),
    'media-buy/buy-products-request.json:predecessor_media_buy_id': (
        REFUSED, 'the buy this one succeeds; ignoring it creates the buy without its lineage'),
    'media-buy/buy-products-request.json:lineage_reason': (
        REFUSED, 'why this buy succeeds its predecessor; it is sent with predecessor_media_buy_id'),
    'media-buy/package-control.json:start_requires_all_creatives_approved': (
        REFUSED, 'blocks first serving until every creative is approved; ignoring it serves earlier'),
    'media-buy/sync-event-sources-request.json:archived': (
        REFUSED, 'archives or restores the source and is then its only change; ignoring it changes nothing the buyer asked for'),
    'governance/sync-plans-request.json:periods': (
        REFUSED, 'partitions the plan budget over time; ignoring it leaves the budget unpartitioned'),
    'governance/check-governance-request.json:budget_period_id': (
        REFUSED, 'asserts the budget period; the schema denies the check on a mismatch'),
    'core/canonical-proposal.json:proposal_initiator': (
        REFUSED, 'marks a seller offer to amend or cancel a buy; ignoring it checks another kind of action'),
    'core/canonical-proposal.json:hold_policy': (
        REFUSED, 'binding hold policy of the proposal being checked'),
    'core/canonical-proposal.json:holds': (
        REFUSED, 'the installments the proposal\'s hold covers; part of what the check approves'),
    'core/canonical-proposal.json:hold_placed_at': (
        REFUSED, 'when the proposal\'s hold was placed; part of the hold the check approves'),
    'core/canonical-proposal.json:hold_rank': (
        DROPPABLE, 'advisory readback of the buyer\'s queue position; it changes no commitment'),
    'core/canonical-forecast-point.json:impression_basis': (
        DROPPABLE, 'describes the methodology behind a DOOH forecast point; it changes no spend or targeting'),
    'core/canonical-forecast-point.json:audience_multiplier': (
        DROPPABLE, 'describes the methodology behind a DOOH forecast point; it changes no spend or targeting'),
    'core/canonical-forecast-point.json:impression_basis_breakdown': (
        DROPPABLE, 'describes the methodology behind a DOOH forecast point; it changes no spend or targeting'),
    # --- creatives ---
    'core/evaluator-spec.json:agent_url': (
        REFUSED, 'names the agent whose features gate and rank the variants; ignoring it evaluates and ranks by nothing'),
    'core/rights-constraint.json:channels': (
        REFUSED, 'channels the rights grant; ignoring it removes the restriction'),
    'core/rights-constraint.json:excluded_channels': (
        REFUSED, 'channels the rights exclude; ignoring it removes the restriction'),
    'core/assets/display-tag-asset.json:sizes': (
        REFUSED, 'canvas sizes the asset renders at; ignoring it turns it into an unsized asset'),
    'creative/video-brief.json:segments': (
        REFUSED, 'the per-segment prompts of the generated video; ignoring them drops the brief'),
    'formats/canonical/video_hosted.json:loudness': (
        REFUSED, 'loudness requirement of the built asset; ignoring it builds without it'),
    'formats/canonical/image_carousel.json:card_image_sizes': (
        REFUSED, 'accepted card image sizes of the built asset; ignoring it builds without them'),
    'creative/sync-creatives-request.json:trackers': (
        REFUSED, 'extra measurement trackers; the schema says an agent that cannot honor them MUST reject them'),
    'creative/sync-creatives-request.json:landing_page_url': (
        REFUSED, 'overrides the click-through destination of the assignment; ignoring it serves the library destination'),
    'creative/sync-creatives-request.json:installment_refs': (
        REFUSED, 'limits the assignment to named installments; ignoring it assigns to every installment'),
    'creative/sync-creatives-request.json:merged_creative_id': (
        REFUSED, 'names the seller-created creative the assignment replaces; ignoring it leaves both assigned'),
    # --- signals and reporting ---
    'core/destination.json:delivery_method': (
        REFUSED, 'operator pin of the delivery rail; the schema says an agent that does not list it MUST reject the pin'),
    'core/reporting-consumer-status.json:offering_id': (
        REFUSED, 'part of the identity of the reporting chain; ignoring it merges chains'),
}


def _canonical_ref(ref):
    return _REMOVED_SCHEMA_VERSION.sub('/schemas/X/', ref)


def _esc(part):
    return part.replace('~', '~0').replace('/', '~1')


def _pointer_get(doc, pointer):
    for part in [p for p in pointer.split('/') if p]:
        part = part.replace('~1', '/').replace('~0', '~')
        doc = doc[int(part)] if isinstance(doc, list) else doc[part]
    return doc


class Bundle:
    """The JSON schemas of one bundle, resolved by $id."""

    def __init__(self, root):
        self.root = Path(root)
        self.docs = {}
        self.by_id = {}
        for path in sorted(self.root.rglob('*.json')):
            rel = path.relative_to(self.root).as_posix()
            if rel.split('/')[0] in ('bundled', 'mcp', '__pycache__'):
                continue
            try:
                doc = json.loads(path.read_text())
            except ValueError:
                continue
            if isinstance(doc, dict) and '$id' in doc:
                self.docs[rel] = doc
                self.by_id[_canonical_ref(doc['$id'])] = rel

    def resolve(self, ref, current_file):
        """(file, pointer, node) for a $ref, or None."""
        base, _, fragment = ref.partition('#')
        if base:
            file = self.by_id.get(_canonical_ref(base))
            if file is None:
                return None
        else:
            file = current_file
        try:
            return file, fragment, _pointer_get(self.docs[file], fragment)
        except (KeyError, IndexError, ValueError):
            return None


class Node:
    __slots__ = ('props', 'owners', 'items', 'values')

    def __init__(self):
        self.props = {}      # property -> Node
        self.owners = {}     # property -> set of "<file>#<pointer>" declaring it here
        self.items = None    # Node of array items
        self.values = None   # Node of additionalProperties / patternProperties values

    def merge(self, other):
        for name, child in other.props.items():
            self.props.setdefault(name, Node()).merge(child)
        for name, owners in other.owners.items():
            self.owners.setdefault(name, set()).update(owners)
        for attr in ('items', 'values'):
            theirs = getattr(other, attr)
            if theirs is not None:
                mine = getattr(self, attr)
                if mine is None:
                    mine = Node()
                    setattr(self, attr, mine)
                mine.merge(theirs)
        return self


def _expand(bundle, node, file, pointer, seen_refs, sink):
    """Collect what the schema at (file, pointer) contributes: its own
    properties, those of its $ref target and of its allOf/oneOf/anyOf
    branches, and the schemas of its items and of its map values."""
    if not isinstance(node, dict):
        return
    ref = node.get('$ref')
    if isinstance(ref, str):
        if ref in seen_refs:
            return
        resolved = bundle.resolve(ref, file)
        if resolved is not None:
            rfile, rpointer, rnode = resolved
            _expand(bundle, rnode, rfile, rpointer, seen_refs | {ref}, sink)
    for key in ('allOf', 'oneOf', 'anyOf'):
        for index, branch in enumerate(node.get(key) or []):
            _expand(bundle, branch, file, f'{pointer}/{key}/{index}', seen_refs, sink)
    for name, prop in (node.get('properties') or {}).items():
        sink['props'].append((name, prop, file, f'{pointer}/properties/{_esc(name)}', f'{file}#{pointer}'))
    if isinstance(node.get('items'), dict):
        sink['items'].append((node['items'], file, f'{pointer}/items'))
    additional = node.get('additionalProperties')
    if isinstance(additional, dict):
        sink['values'].append((additional, file, f'{pointer}/additionalProperties'))
    for pattern, sub in (node.get('patternProperties') or {}).items():
        if isinstance(sub, dict):
            sink['values'].append((sub, file, f'{pointer}/patternProperties/{_esc(pattern)}'))


def build_trie(bundle, node, file, pointer, path_stack=frozenset(), depth=0):
    result = Node()
    key = (file, pointer)
    if key in path_stack or depth > 60:
        return result
    stack = path_stack | {key}
    sink = {'props': [], 'items': [], 'values': []}
    _expand(bundle, node, file, pointer, frozenset(), sink)
    for name, prop, pfile, ppointer, owner in sink['props']:
        child = build_trie(bundle, prop, pfile, ppointer, stack, depth + 1)
        result.props.setdefault(name, Node()).merge(child)
        result.owners.setdefault(name, set()).add(owner)
    for attr, entries in (('items', sink['items']), ('values', sink['values'])):
        for sub, sfile, spointer in entries:
            child = build_trie(bundle, sub, sfile, spointer, stack, depth + 1)
            mine = getattr(result, attr)
            if mine is None:
                mine = Node()
                setattr(result, attr, mine)
            mine.merge(child)
    return result


def tool_request_schemas(tool_schemas):
    return [s for s in tool_schemas if s.endswith('-request.json') and s not in EXCLUDED_TOOL_SCHEMAS]


def tool_name(schema_path):
    return Path(schema_path).name[:-len('-request.json')].replace('-', '_')


def request_type_name(schema_path):
    return ''.join(part.capitalize() for part in Path(schema_path).name[:-len('.json')].split('-'))


def tool_tries(bundle, schemas):
    tries = {}
    for schema in schemas:
        doc = bundle.docs.get(schema)
        if doc is None:
            continue
        tries[schema] = build_trie(bundle, doc, schema, '')
    return tries


def declared_properties(tries):
    """{"<file>#<pointer>": sorted properties} over every trie."""
    owners = {}

    def visit(node):
        for name, owner_set in node.owners.items():
            for owner in owner_set:
                owners.setdefault(owner, set()).add(name)
        for child in node.props.values():
            visit(child)
        for child in (node.items, node.values):
            if child is not None:
                visit(child)

    for trie in tries.values():
        visit(trie)
    return {owner: sorted(names) for owner, names in sorted(owners.items())}


def extract_baseline(bundle_dir, tool_schemas):
    bundle = Bundle(bundle_dir)
    schemas = tool_request_schemas(tool_schemas)
    tries = tool_tries(bundle, schemas)
    return {
        'bundle': BASELINE_BUNDLE,
        'tools': sorted(s for s in schemas if s in tries),
        'declared': declared_properties(tries),
    }


def load_baseline():
    return json.loads(BASELINE_PATH.read_text())


def new_request_fields(bundle, tool_schemas, baseline, classes=None):
    """{tool schema: {path: (key, class, reason)}} for the outermost properties
    the bundle adds. Raises ValueError listing every new property with no class."""
    classes = REQUEST_FIELD_CLASSES if classes is None else classes
    known = {owner: set(names) for owner, names in baseline['declared'].items()}
    tries = tool_tries(bundle, tool_request_schemas(tool_schemas))
    found = {}
    unclassified = {}
    used = set()

    def key_of(owner, name):
        file, _, pointer = owner.partition('#')
        return (f'{file}#{pointer}' if pointer else file) + ':' + name

    def is_new(owners, name):
        return all(name not in known.get(owner, ()) for owner in owners)

    def visit(node, path, out):
        for name, child in sorted(node.props.items()):
            owners = node.owners.get(name, set())
            here = f'{path}{name}'
            if owners and is_new(owners, name):
                chosen = None
                for owner in sorted(owners):
                    for k in (key_of(owner, name), key_of(owner.split('#')[0], name)):
                        if k in classes and chosen is None:
                            chosen = k
                if chosen is None:
                    for owner in sorted(owners):
                        unclassified.setdefault(key_of(owner, name), here)
                else:
                    used.add(chosen)
                    out[here] = (chosen,) + tuple(classes[chosen])
            else:
                visit(child, here + '.', out)
        if node.items is not None:
            visit(node.items, (path[:-1] if path.endswith('.') else path) + '[].', out)
        if node.values is not None:
            visit(node.values, (path[:-1] if path.endswith('.') else path) + '{}.', out)

    for schema, trie in tries.items():
        out = {}
        visit(trie, '', out)
        if out:
            found[schema] = out
    if unclassified:
        lines = ''.join(f'\n  {k}  (first seen at {p})' for k, p in sorted(unclassified.items()))
        raise ValueError(
            'new request properties without a class in REQUEST_FIELD_CLASSES '
            '(generate.py request guard; docs/reference/versioning.mdx rule 4):' + lines)
    stale = sorted(set(classes) - used)
    if stale:
        raise ValueError(
            'REQUEST_FIELD_CLASSES entries that match no new request property '
            '(remove them, or the bundle moved the property):' + ''.join(f'\n  {k}' for k in stale))
    return found


def go_string(value):
    return json.dumps(value)


def render_go(version, tool_schemas, found):
    # list_creative_formats has a request schema under media-buy/ and one under
    # creative/; both are one tool and one Go type.
    schemas = []
    seen_tools = set()
    for schema in tool_request_schemas(tool_schemas):
        if tool_name(schema) not in seen_tools:
            seen_tools.add(tool_name(schema))
            schemas.append(schema)
        elif found.get(schema):
            raise ValueError(f'{schema} adds request fields to a tool that has another request schema')
    out = [
        '// Code generated by generate.py --request-version-guard from AdCP JSON schemas. DO NOT EDIT.',
        f'// AdCP schema version: {version}; baseline: AdCP {BASELINE_BUNDLE} (schemas/request_properties_3_2_2.json)',
        '',
        'package adcp',
        '',
        'import "reflect"',
        '',
        '// requestGuardTools names the AdCP tool of every request type the version guard knows.',
        'var requestGuardTools = map[reflect.Type]string{',
    ]
    for schema in schemas:
        out.append(f'\treflect.TypeFor[{request_type_name(schema)}](): {go_string(tool_name(schema))},')
    out += [
        '}',
        '',
        '// requestGuardFields lists, per tool, the request properties that exist in',
        f'// AdCP {version} and not in AdCP {BASELINE_BUNDLE}, by JSON path ("[]" is an array',
        '// element, "{}" a map value), with the class of each (see request_guard.py).',
        'var requestGuardFields = map[string]map[string]requestGuardField{',
    ]
    reasons = {}
    for schema in schemas:
        fields = found.get(schema)
        if not fields:
            continue
        out.append(f'\t{go_string(tool_name(schema))}: {{')
        for path, (key, cls, reason) in sorted(fields.items()):
            reasons[key] = reason
            go_class = 'FieldRefused' if cls == REFUSED else 'FieldDroppable'
            out.append(f'\t\t{go_string(path)}: {{{go_class}, {go_string(key)}}},')
        out.append('\t},')
    out += [
        '}',
        '',
        '// requestGuardReasons says why each property of requestGuardFields has its class,',
        '// keyed by the schema node that declares it.',
        'var requestGuardReasons = map[string]string{',
    ]
    for key, reason in sorted(reasons.items()):
        out.append(f'\t{go_string(key)}: {go_string(reason)},')
    out.append('}')
    return '\n'.join(out) + '\n'


def main(argv):
    """python3 request_guard.py --extract-request-baseline DIR  (rewrites the baseline)"""
    sys.path.insert(0, str(HERE))
    import generate as gen
    if len(argv) == 3 and argv[1] == '--extract-request-baseline':
        data = extract_baseline(argv[2], gen.TOOL_SCHEMAS)
        BASELINE_PATH.write_text(json.dumps(data, indent=1, sort_keys=False) + '\n')
        return 0
    print(main.__doc__, file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
