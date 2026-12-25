#!/usr/bin/env python3
"""Write adcp/v3/testdata/roundtrip/cases.json: one or more schema-valid payloads
for every generated struct, together populating every property it declares.

TestGeneratedTypesRoundTripSchemaValidPayloads (adcp/v3/round_trip_test.go)
decodes each payload into its Go type and encodes it again, and fails when a
property is lost or invented. This tool needs the downloaded bundle and the
`jsonschema` and `referencing` Python packages (the dev image has them); CI only
runs the Go test and `lint.py`, which fails when the cases no longer cover a
property of the bundle. Run it after a schema bump:

    cd adcp/v3/schemas && python3 roundtrip_fixtures.py

A property no valid payload could be built for is listed in the file under
"unreachable" with the validation error that stopped it; lint.py counts those
entries as covered. The tool builds a payload per property with the type's own
required set, one oneOf branch and the repairs the validator asks for (a
const, an enum value, a missing required property); it does not solve every
conditional schema, which is what the unreachable list shows. It gives up on a
payload of every nested property when that is slow to validate, so two runs can
differ in which payloads they keep and in which hard properties they reach.
"""
import copy
import json
import multiprocessing
import os
import re
import signal
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import generate as gen  # noqa: E402

OUT = HERE.parent / 'testdata' / 'roundtrip' / 'cases.json'
TYPE_SECONDS = 900

POOL = [
    'abc', 'a_b', 'a-b', 'a.b.c', 'a1', 'A1', 'AB', 'ABC', 'USD', 'US', 'US-CA', 'example.com',
    'https://example.com/x', 'https://example.com', 'P1D', 'PT1H', 'P1DT1H', '1.0', '3.3', '3.3.4',
    '10:00', '09:30', '19:30', '2026-01-15', '12345678', '123', '1', 'x_abc', 'adcp/request-signing/v1',
    'sha256:' + 'a' * 64, 'a' * 64, 'A' * 64, 'a' * 43, 'a' * 16, 'a' * 32, '#ff00aa', '00:00:05', '10%',
    '1:1', '16:9', 'en', 'en-US', 'a/b', '/a', 'text/plain', 'application/json', 'GDPR_CONSENT_1',
    'custom:abc', 'a:b', 'x', 'X1', 'dataset', 'file_transfer', 'adcp:x', 'a.json', '1.2', 'US-CA1', 'a' * 8,
    'DEUTDEFF', 'DE89370400440532013000', 'aa', 'ab.cd.ef', 'AB12', 'ab12', 'http://x.example/p', 'P0DT1H',
    'PT0S', 'P0D', 'sha256-' + 'A' * 43 + '=', 'abcd', '@a/b', 'x_a', 'a b',
]


class Timeout(Exception):
    pass


def _alarm(*_):
    raise Timeout()


# --------------------------------------------------------------------------- schemas

def load_docs():
    docs = {}
    for f in HERE.rglob('*.json'):
        rel = f.relative_to(HERE).as_posix()
        if rel.split('/')[0] in ('bundled', 'mcp'):
            continue
        try:
            d = json.loads(f.read_text())
        except ValueError:
            continue
        if isinstance(d, dict) and '$id' in d:
            docs[d['$id']] = d
    return docs


def make_registry(docs):
    from referencing import Registry, Resource
    from referencing.jsonschema import DRAFT7
    return Registry().with_resources(
        [(k, Resource.from_contents(v, default_specification=DRAFT7)) for k, v in docs.items()]
    )


def json_pointer(doc, pointer):
    node = doc
    for part in [p for p in pointer.split('/') if p]:
        part = part.replace('~1', '/').replace('~0', '~')
        node = node[int(part)] if isinstance(node, list) else node[part]
    return node


class Bundle:
    def __init__(self):
        self.docs = load_docs()
        self.registry = make_registry(self.docs)
        self.by_rel = {}
        for k, v in self.docs.items():
            m = re.match(r'^https://adcontextprotocol\.org/schemas/[^/]+/(.+)$', k)
            if m:
                self.by_rel[m.group(1)] = v

    def resolve(self, ref, doc):
        """(schema, doc) for a $ref seen inside `doc`."""
        if ref.startswith('#'):
            return json_pointer(doc, ref[1:]), doc
        m = re.match(r'^(?:https://adcontextprotocol\.org)?/schemas/[^/]+/(.+?\.json)(#.*)?$', ref)
        if not m:
            raise KeyError(ref)
        target = self.by_rel[m.group(1)]
        if m.group(2):
            return json_pointer(target, m.group(2)[1:]), target
        return target, target

    def follow(self, schema, doc):
        """Follow a $ref chain; sibling keywords of the $ref win."""
        n = 0
        if isinstance(schema, bool):
            return {}, doc
        while isinstance(schema, dict) and '$ref' in schema and n < 20:
            n += 1
            rest = {k: v for k, v in schema.items() if k != '$ref'}
            target, doc = self.resolve(schema['$ref'], doc)
            schema = {**target, **rest}
        return schema, doc

    def merge(self, a, b):
        out = dict(a)
        for k, v in b.items():
            if k == 'properties':
                both = dict(out.get(k, {}))
                for name, prop in v.items():
                    # a property both sides declare must satisfy both
                    both[name] = {'allOf': [both[name], prop]} if name in both else prop
                out[k] = both
            elif k == 'required':
                out[k] = list(dict.fromkeys(out.get(k, []) + v))
            else:
                out.setdefault(k, v)
        return out

    def norm(self, schema, doc):
        """Resolve refs and fold allOf into one schema."""
        schema, doc = self.follow(schema, doc)
        if 'allOf' in schema:
            base = {k: v for k, v in schema.items() if k != 'allOf'}
            for branch in schema['allOf']:
                nb, d2 = self.norm(branch, doc)
                base = self.merge(base, self.fix_local_refs(nb, d2, doc))
            schema = base
        return schema, doc

    def fix_local_refs(self, schema, from_doc, to_doc):
        # A branch from another document may hold '#/...' refs; leave them, since
        # follow() resolves them against the document tracked with the value.
        return schema

    def union_props(self, schema, doc, depth=0, seen=None):
        """{name: (schema, doc)} over the schema and every branch it composes."""
        seen = seen if seen is not None else set()
        out = {}
        if depth > 8 or not isinstance(schema, dict):
            return out
        key = id(schema)
        if key in seen:
            return out
        seen.add(key)
        s, d = self.follow(schema, doc)
        for name, prop in (s.get('properties') or {}).items():
            out.setdefault(name, (prop, d))
        for kw in ('allOf', 'oneOf', 'anyOf'):
            for branch in s.get(kw) or []:
                for name, v in self.union_props(branch, d, depth + 1, seen).items():
                    out.setdefault(name, v)
        for kw in ('if', 'then', 'else'):
            if isinstance(s.get(kw), dict):
                for name, v in self.union_props(s[kw], d, depth + 1, seen).items():
                    out.setdefault(name, v)
        return out


# --------------------------------------------------------------------------- values

def _render(parsed, sre):
    out = []
    for op, av in parsed:
        name = str(op)
        if name == 'LITERAL':
            out.append(chr(av))
        elif name == 'NOT_LITERAL':
            out.append('a' if av != ord('a') else 'b')
        elif name == 'ANY':
            out.append('a')
        elif name == 'IN':
            negate = any(str(o) == 'NEGATE' for o, _ in av)
            pick = None
            for o, v in av:
                n = str(o)
                if n == 'LITERAL':
                    pick = chr(v)
                elif n == 'RANGE':
                    pick = chr(v[0])
                elif n == 'CATEGORY':
                    pick = {'CATEGORY_DIGIT': '1', 'CATEGORY_WORD': 'a', 'CATEGORY_SPACE': ' '}.get(str(v), 'a')
                if pick is not None and not negate:
                    break
            if negate:
                chosen = {c for o, v in av if str(o) == 'LITERAL' for c in [chr(v)]}
                pick = next(c for c in 'aZ0_-' if c not in chosen)
            out.append(pick or 'a')
        elif name in ('MAX_REPEAT', 'MIN_REPEAT'):
            lo, hi, sub = av
            out.append(_render(sub, sre) * lo)
        elif name == 'SUBPATTERN':
            out.append(_render(av[3], sre))
        elif name == 'BRANCH':
            out.append(_render(av[1][0], sre))
        elif name in ('AT', 'ASSERT', 'ASSERT_NOT'):
            pass
        else:
            raise ValueError(name)
    return ''.join(out)


def pattern_value(pattern, min_len=0, max_len=None):
    """A string matching `pattern`: built from its parse, else one of POOL."""
    def fits(c):
        try:
            return bool(re.search(pattern, c)) and len(c) >= min_len and (max_len is None or len(c) <= max_len)
        except re.error:
            return False
    try:
        import re._parser as sre
        built = _render(sre.parse(pattern), sre)
        if len(built) < min_len and built:
            built = (built * (min_len // len(built) + 1))
        if fits(built):
            return built
    except Exception:
        pass
    for candidate in POOL:
        if fits(candidate):
            return candidate
    return None


class Gen:
    """Build an instance of a schema. `v` picks oneOf/anyOf branches, enum ends
    and whether numbers and booleans are zero/false. `full` fills every
    property of nested objects, not only the required ones."""

    MAX_DEPTH = 7

    def __init__(self, bundle, v, full):
        self.b = bundle
        self.v = v
        self.full = full

    def pinned(self, s, doc):
        """{property: value} the schema fixes with a const."""
        out = {}
        for name, prop in (s.get('properties') or {}).items():
            ps, _ = self.b.norm(prop, doc)
            if isinstance(ps, dict) and 'const' in ps:
                out[name] = ps['const']
        return out

    def compatible(self, branch, doc, pinned):
        """False when the branch fixes a pinned property to another value."""
        for name, (prop, d) in self.b.union_props(branch, doc).items():
            if name in pinned:
                ps, _ = self.b.norm(prop, d)
                if 'const' in ps and ps['const'] != pinned[name]:
                    return False
                if 'enum' in ps and pinned[name] not in ps['enum']:
                    return False
        return True

    def gen(self, schema, doc, depth=0, forced=()):
        s, doc = self.b.norm(schema, doc)
        if 'const' in s:
            return s['const']
        if 'enum' in s:
            e = s['enum']
            return e[0] if self.v % 2 == 0 else e[-1]
        for kw in ('oneOf', 'anyOf'):
            if s.get(kw):
                branches = s[kw]
                idx = list(range(len(branches)))
                if forced:
                    fit = [i for i in idx if set(forced) <= set(self.b.union_props(branches[i], doc))]
                    idx = fit or idx
                pinned = self.pinned(s, doc)
                if pinned:
                    fit = [i for i in idx if self.compatible(branches[i], doc, pinned)]
                    idx = fit or idx
                pick = idx[(self.v // 2) % len(idx)]
                nb, d2 = self.b.norm(branches[pick], doc)
                base = {k: v for k, v in s.items() if k != kw}
                return self.gen(self.b.merge(nb, base), d2, depth, forced)
        t = s.get('type')
        if isinstance(t, list):
            t = [x for x in t if x != 'null'][0]
        if t is None:
            if 'properties' in s:
                t = 'object'
            elif 'items' in s:
                t = 'array'
            elif 'format' in s or 'pattern' in s:
                t = 'string'
            else:
                return {'k': 'v'}
        if t == 'object':
            if depth > self.MAX_DEPTH:
                return {}
            props = s.get('properties', {})
            req = set(s.get('required', []))
            out = {}
            for name, prop in props.items():
                if isinstance(prop, bool):
                    continue
                if (self.full and depth > 0) or name in req or name in forced:
                    out[name] = self.gen(prop, doc, depth + 1)
            for name, prop in props.items():
                if len(out) >= s.get('minProperties', 0):
                    break
                if name not in out and not isinstance(prop, bool):
                    out[name] = self.gen(prop, doc, depth + 1)
            ap = s.get('additionalProperties')
            if not props and not isinstance(ap, dict) and len(out) < s.get('minProperties', 0):
                out['key1'] = 'v'
            if isinstance(ap, dict) and not props:
                key = 'key1'
                pn = s.get('propertyNames')
                if pn:
                    pn, _ = self.b.norm(pn, doc)
                    if 'enum' in pn:
                        key = pn['enum'][0]
                    elif 'pattern' in pn:
                        key = pattern_value(pn['pattern']) or key
                out[key] = self.gen(ap, doc, depth + 1)
            return out
        if t == 'array':
            if depth > self.MAX_DEPTH:
                return []
            it = s.get('items', {})
            if isinstance(it, bool):
                it = {}
            n = max(1, s.get('minItems', 1))
            if isinstance(it, list):
                return [self.gen(x, doc, depth + 1) for x in it]
            items = [self.gen(it, doc, depth + 1) for _ in range(n)]
            contains = s.get('contains')
            if isinstance(contains, dict):
                items[0] = self.gen({'allOf': [it, contains]}, doc, depth + 1)
            return items
        if t == 'string':
            fmt, pat = s.get('format'), s.get('pattern')
            if pat:
                c = pattern_value(pat, s.get('minLength', 0), s.get('maxLength'))
                if c is not None:
                    return c
            if fmt == 'date-time':
                return '2026-01-15T10:00:00Z'
            if fmt == 'date':
                return '2026-01-15'
            if fmt == 'uri':
                return 'https://example.com/x'
            if fmt == 'email':
                return 'a@example.com'
            if fmt == 'uuid':
                return '123e4567-e89b-12d3-a456-426614174000'
            return 'v' * max(s.get('minLength', 1), 1)
        if t in ('integer', 'number'):
            low, high = s.get('minimum'), s.get('maximum')
            ex = s.get('exclusiveMinimum')
            if isinstance(ex, (int, float)) and not isinstance(ex, bool):
                low = ex + 1 if t == 'integer' else ex + 0.5
            zero_ok = (low is None or low <= 0) and (high is None or high >= 0)
            if self.v % 2 == 1 and zero_ok:
                return 0
            val = low if low is not None else 1
            if val == 0 and not zero_ok:
                val = 1
            return int(val) if t == 'integer' else float(val)
        if t == 'boolean':
            return self.v % 2 == 0
        if t == 'null':
            return None
        return None


# --------------------------------------------------------------------------- validation

class Checker:
    def __init__(self, bundle):
        self.b = bundle
        from jsonschema import Draft7Validator
        self.Validator = Draft7Validator
        self.cache = {}

    def validator(self, spec):
        v = self.cache.get(spec)
        if v is None:
            path, _, pointer = spec.partition('#')
            doc = self.b.by_rel[path]
            ref = {'$ref': doc['$id'] + ('#' + pointer if pointer else '')}
            v = self.cache[spec] = self.Validator(ref, registry=self.b.registry)
        return v

    def valid(self, spec, instance):
        return self.validator(spec).is_valid(instance)

    def first_error(self, spec, instance):
        from jsonschema.exceptions import best_match
        err = best_match(self.validator(spec).iter_errors(instance))
        if err is None:
            return None
        where = '/'.join(str(p) for p in err.absolute_path)
        return f'{err.validator} at /{where}: {err.message[:90]}'

    def missing(self, spec, instance):
        """[(path, name)] of required properties validation reports missing."""
        out = []

        def walk(err):
            m = MISSING.search(err.message) if err.validator == 'required' else None
            if m:
                out.append((list(err.absolute_path), m.group(1)))
            for sub in err.context or []:
                walk(sub)
        for e in self.validator(spec).iter_errors(instance):
            walk(e)
        return out


MISSING = re.compile(r"'([^']+)' is a required property")


def at_path(instance, path):
    node = instance
    for key in path:
        node = node[key]
    return node


# --------------------------------------------------------------------------- per type

def top_props(entry):
    props = list(gen.schema_properties(entry['schema_obj']))
    for extra in gen.ENVELOPE_FIELDS.get(entry['name'], ()):
        if extra not in props:
            props.append(extra)
    return props


def prop_schema(bundle, entry, name):
    spec = entry['schema']
    doc = bundle.by_rel[spec.split('#')[0]]
    pm = bundle.union_props(gen.load_schema_spec(spec), doc)
    if name in pm:
        return pm[name]
    if name in gen.ENVELOPE_FIELDS.get(entry['name'], ()):
        env = bundle.by_rel[gen.ENVELOPE_SCHEMA]
        return env['properties'][name], env
    return None


DEPENDENCY = re.compile(r"'([^']+)' is a dependency of")


def fix_one(bundle, checker, spec, payload, err, g):
    """Apply the repair the best-matching validation error asks for; False
    when it asks for something this tool cannot build."""
    path = list(err.absolute_path)
    try:
        if err.validator in ('const', 'enum'):
            if not path:
                return False
            value = err.validator_value
            if err.validator == 'enum':
                value = value[0]
            at_path(payload, path[:-1])[path[-1]] = copy.deepcopy(value)
            return True
        m = None
        if err.validator == 'required':
            m = MISSING.search(err.message)
        elif err.validator in ('dependencies', 'dependentRequired'):
            m = DEPENDENCY.search(err.message)
        if not m:
            return False
        node = at_path(payload, path)
        found = bundle_prop(bundle, spec, path, m.group(1))
        if found is None or not isinstance(node, dict):
            return False
        node[m.group(1)] = g.gen(found[0], found[1], len(path) + 1)
        return True
    except (KeyError, IndexError, TypeError):
        return False


def fix(bundle, checker, spec, payload, g):
    """Repair `payload` in place until it validates; True when it does."""
    from jsonschema.exceptions import best_match
    for _ in range(30):
        err = best_match(checker.validator(spec).iter_errors(payload))
        if err is None:
            return True
        if not fix_one(bundle, checker, spec, payload, err, g) and not hop(bundle, checker, spec, payload, err):
            # a oneOf/anyOf failed: repair the branch that is closest to valid
            inner = nearest_branch_error(err)
            if inner is None or not fix_one(bundle, checker, spec, payload, inner, g):
                return False
    return checker.valid(spec, payload)


def nearest_branch_error(err):
    """The best error of the oneOf/anyOf branch with the fewest errors."""
    from jsonschema.exceptions import best_match
    while err is not None and err.context:
        groups = {}
        for sub in err.context:
            groups.setdefault(sub.relative_schema_path[0], []).append(sub)
        err = best_match(min(groups.values(), key=len))
        if err is not None and err.validator not in ('oneOf', 'anyOf'):
            return err
    return None


def hop(bundle, checker, spec, payload, err):
    """For a failed oneOf/anyOf/not/if: move an enum-valued property of the object
    (a discriminator such as `state`) to a value under which the payload, once
    repaired, validates; else to the value that leaves fewest errors."""
    if err.validator not in ('oneOf', 'anyOf', 'not', 'if', 'then', 'else', 'allOf'):
        return False
    path = list(err.absolute_path)
    try:
        node = at_path(payload, path)
    except (KeyError, IndexError, TypeError):
        return False
    if not isinstance(node, dict):
        return False

    def flat(e):
        return 1 + sum(flat(c) for c in e.context or [])

    def count(instance):
        return sum(flat(e) for e in checker.validator(spec).iter_errors(instance))

    g = Gen(bundle, 0, False)
    best = (count(payload), None)
    import time
    deadline = time.monotonic() + HOP_SECONDS
    candidates = list(node)
    if err.validator in ('not', 'if', 'then', 'else'):
        # a property the payload lacks may be the one whose value the rule reads
        candidates += [key for key in bundle_object(bundle, spec, path) if key not in node]
    for key in candidates:
        if time.monotonic() > deadline:
            break
        found = bundle_prop(bundle, spec, path, key)
        if found is None:
            continue
        sch, _ = bundle.follow(*found)
        values = sch.get('enum') or ([sch['const']] if 'const' in sch else [])
        for value in values:
            if key in node and value == node[key]:
                continue
            trial = copy.deepcopy(payload)
            at_path(trial, path)[key] = value
            if repair_required(bundle, checker, spec, trial, g):
                payload.clear()
                payload.update(trial)
                return True
            n = count(trial)
            if n < best[0]:
                best = (n, (key, value))
    if best[1] is None:
        return False
    node[best[1][0]] = best[1][1]
    return True


def repair_required(bundle, checker, spec, payload, g):
    """fix() without hop: only const/enum/required/dependency repairs."""
    from jsonschema.exceptions import best_match
    for _ in range(12):
        err = best_match(checker.validator(spec).iter_errors(payload))
        if err is None:
            return True
        if not fix_one(bundle, checker, spec, payload, err, g):
            inner = nearest_branch_error(err)
            if inner is None or not fix_one(bundle, checker, spec, payload, inner, g):
                return False
    return checker.valid(spec, payload)


def bundle_object(bundle, spec, path):
    """{name: (schema, doc)} of the properties of the object at instance `path`."""
    s = gen.load_schema_spec(spec)
    node = (s, bundle.by_rel[spec.split('#')[0]])
    for key in path:
        if isinstance(key, int):
            sch, d = bundle.follow(*node)
            items = sch.get('items')
            if items is None:
                return {}
            node = (items, d)
        else:
            pm = bundle.union_props(*node)
            if key not in pm:
                return {}
            node = pm[key]
    return bundle.union_props(*node)


def bundle_prop(bundle, spec, path, name):
    """Schema of property `name` of the object at instance `path`."""
    s = gen.load_schema_spec(spec)
    node = (s, bundle.by_rel[spec.split('#')[0]])
    for key in path:
        if isinstance(key, int):
            sch, d = bundle.follow(*node)
            items = sch.get('items')
            if items is None:
                for kw in ('allOf', 'oneOf', 'anyOf'):
                    for br in sch.get(kw) or []:
                        b2, d2 = bundle.follow(br, d)
                        if b2.get('items') is not None:
                            items, d = b2['items'], d2
                            break
                    if items is not None:
                        break
            if items is None:
                return None
            node = (items, d)
        else:
            pm = bundle.union_props(*node)
            if key not in pm:
                return None
            node = pm[key]
    return bundle.union_props(*node).get(name)


def build(bundle, checker, entry, prop, v, full):
    """A schema-valid payload carrying `prop`, or (None, why)."""
    spec = entry['schema']
    doc = bundle.by_rel[spec.split('#')[0]]
    root = gen.load_schema_spec(spec)
    g = Gen(bundle, v, full)
    payload = g.gen(root, doc, 0, forced=(prop,))
    if not isinstance(payload, dict):
        return None, 'schema is not an object'
    ps = prop_schema(bundle, entry, prop)
    if ps is None:
        return None, 'no schema for the property'
    payload[prop] = g.gen(ps[0], ps[1], 1)
    if fix(bundle, checker, spec, payload, g):
        return payload, None
    # drop other optional properties that conflict with `prop`
    required = set(root.get('required', [])) if isinstance(root, dict) else set()
    for other in [k for k in list(payload) if k != prop and k not in required][:8]:
        saved = payload.pop(other)
        if fix(bundle, checker, spec, payload, g):
            return payload, None
        payload[other] = saved
    return None, checker.first_error(spec, payload)


SLOW_BUILD_SECONDS = 3.0
HOP_SECONDS = 4.0
FULL_BUILD_SECONDS = 20


def cases_for(bundle, checker, entry):
    import time
    type_started = time.monotonic()
    slow_full = False
    slow_type = False
    spec = entry['schema']
    props = top_props(entry)
    pools = {0: [], 1: []}   # variant parity -> [payload]
    covered = set()
    reasons = {}
    for prop in props:
        why = None
        for parity in (0, 1):
            if parity == 1 and slow_type:
                continue  # each payload of this type is slow to check: skip the zero/false pass
            made = None
            attempts = [(parity, True), (parity + 2, True)] + [(parity + k, False) for k in (0, 2, 4, 6)]
            for v, full in attempts:
                if full and slow_full:
                    continue
                started = time.monotonic()
                if started - type_started > TYPE_SECONDS:
                    raise Timeout()
                if full:
                    signal.alarm(FULL_BUILD_SECONDS)
                try:
                    made, why = build(bundle, checker, entry, prop, v, full)
                except Timeout:
                    made, why = None, 'a payload of every nested property is too slow to check'
                    slow_full = True
                except (KeyError, IndexError, TypeError, ValueError, RecursionError) as exc:
                    made, why = None, f'tool error: {type(exc).__name__}: {exc}'
                finally:
                    signal.alarm(0)
                if full and time.monotonic() - started > SLOW_BUILD_SECONDS:
                    slow_full = True  # a payload of every nested property is too slow to check for this type
                if not full and time.monotonic() - started > 2 * SLOW_BUILD_SECONDS:
                    slow_type = True
                if made is not None:
                    break
            if made is None:
                continue
            covered.add(prop)
            for existing in pools[parity]:
                if prop in existing:
                    break
                trial = dict(existing)
                trial[prop] = made[prop]
                if checker.valid(spec, trial):
                    existing[prop] = made[prop]
                    break
            else:
                pools[parity].append(made)
        if prop not in covered:
            reasons[prop] = why or 'no valid payload found'
    cases = []
    seen = []
    for parity in (0, 1):
        for payload in pools[parity]:
            if payload not in seen:
                seen.append(payload)
                cases.append({'payload': payload})
    return cases, reasons


def work(name):
    bundle, checker, entry = WORK['bundle'], WORK['checker'], WORK['entries'][name]
    signal.signal(signal.SIGALRM, _alarm)
    try:
        cases, reasons = cases_for(bundle, checker, entry)
        return name, entry['schema'], cases, reasons
    except Timeout:
        return name, entry['schema'], [], {p: 'timed out' for p in top_props(entry)}


WORK = {}


def init():
    bundle = Bundle()
    WORK['bundle'] = bundle
    WORK['checker'] = Checker(bundle)
    WORK['entries'] = {e['name']: e for e in gen.generated_schema_entries() if e.get('kind') == 'struct'}


def write_cases(path, version, types):
    """One line per type's header and per payload, so a bump diffs by payload."""
    def line(value):
        return json.dumps(value, sort_keys=True, separators=(',', ':'))

    out = ['{', f'"bundle": {line(version)},', '"types": {']
    names = sorted(types)
    for i, name in enumerate(names):
        t = types[name]
        out.append(f'{line(name)}: {{"schema": {line(t["schema"])}, "unreachable": {line(t["unreachable"])}, "cases": [')
        for j, case in enumerate(t['cases']):
            out.append(line(case) + (',' if j + 1 < len(t['cases']) else ''))
        out.append(']}' + (',' if i + 1 < len(names) else ''))
    out += ['}', '}', '']
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text('\n'.join(out))


def main():
    only = sys.argv[1:]
    init()
    names = sorted(WORK['entries'])
    if only:
        names = [n for n in names if n in only]
    results = []
    with multiprocessing.Pool(max(1, (os.cpu_count() or 2) - 1), initializer=init) as pool:
        for done, result in enumerate(pool.imap_unordered(work, names, chunksize=1), 1):
            results.append(result)
            if done % 25 == 0 or done == len(names):
                print(f'{done}/{len(names)} types', file=sys.stderr, flush=True)
    types = {}
    for name, spec, cases, reasons in results:
        types[name] = {'schema': spec, 'cases': cases, 'unreachable': reasons}
    if only:
        for name, spec, cases, reasons in sorted(results):
            print(name, len(cases), 'payloads;', len(reasons), 'unreachable', file=sys.stderr)
            for prop, why in reasons.items():
                print(f'   {prop}: {why}', file=sys.stderr)
        return
    version = (HERE / 'VERSION').read_text().strip()
    write_cases(OUT, version, types)
    total = sum(len(t['cases']) for t in types.values())
    un = sum(len(t['unreachable']) for t in types.values())
    print(f'{len(types)} types, {total} payloads, {un} properties unreachable', file=sys.stderr)


if __name__ == '__main__':
    main()
