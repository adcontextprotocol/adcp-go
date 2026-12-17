import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import generate as gen  # noqa: E402
import request_guard as rg  # noqa: E402

BASE = 'https://adcontextprotocol.org/schemas/%s/'


def write_bundle(root, version, request, **extra):
    """A one-tool bundle: tools/thing-request.json plus any other schemas by relative name."""
    files = {'tools/thing-request.json': request}
    files.update(extra)
    for rel, doc in files.items():
        doc = dict(doc)
        doc['$id'] = BASE % version + rel
        path = Path(root) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(doc))


def ref(version, rel):
    return {'$ref': BASE % version + rel}


class RequestGuardTest(unittest.TestCase):
    schemas = ['tools/thing-request.json']

    def bundles(self, old_request, new_request, old_extra=None, new_extra=None):
        old, new = tempfile.TemporaryDirectory(), tempfile.TemporaryDirectory()
        self.addCleanup(old.cleanup)
        self.addCleanup(new.cleanup)
        write_bundle(old.name, '3.2.2', old_request, **(old_extra or {}))
        write_bundle(new.name, '3.3.5', new_request, **(new_extra or {}))
        baseline = rg.extract_baseline(old.name, self.schemas)
        return rg.Bundle(new.name), baseline

    def test_new_property_is_found_at_its_path_and_needs_a_class(self):
        obj = lambda props: {'type': 'object', 'properties': props}
        old = obj({'packages': {'type': 'array', 'items': obj({'name': {'type': 'string'}})}})
        new = obj({'packages': {'type': 'array', 'items': obj({
            'name': {'type': 'string'}, 'gate': {'type': 'boolean'}})}})
        bundle, baseline = self.bundles(old, new)

        with self.assertRaises(ValueError) as caught:
            rg.new_request_fields(bundle, self.schemas, baseline, classes={})
        self.assertIn('tools/thing-request.json#/properties/packages/items:gate', str(caught.exception))

        classes = {'tools/thing-request.json:gate': (rg.REFUSED, 'gates serving')}
        found = rg.new_request_fields(bundle, self.schemas, baseline, classes=classes)
        self.assertEqual(
            {'packages[].gate': ('tools/thing-request.json:gate', rg.REFUSED, 'gates serving')},
            found['tools/thing-request.json'])

    def test_a_class_for_no_new_property_is_stale(self):
        obj = {'type': 'object', 'properties': {'a': {'type': 'string'}}}
        bundle, baseline = self.bundles(obj, obj)
        with self.assertRaises(ValueError) as caught:
            rg.new_request_fields(bundle, self.schemas, baseline,
                                  classes={'tools/thing-request.json:gone': (rg.DROPPABLE, 'x')})
        self.assertIn('gone', str(caught.exception))

    def test_only_the_outermost_new_property_is_listed(self):
        old = {'type': 'object', 'properties': {}}
        new = {'type': 'object', 'properties': {'outer': {'type': 'object', 'properties': {'inner': {'type': 'string'}}}}}
        bundle, baseline = self.bundles(old, new)
        classes = {'tools/thing-request.json:outer': (rg.REFUSED, 'x')}
        found = rg.new_request_fields(bundle, self.schemas, baseline, classes=classes)
        self.assertEqual(['outer'], list(found['tools/thing-request.json']))

    def test_properties_behind_ref_allof_oneof_and_map_values_are_reached(self):
        def schema(version, extra_in_shared):
            props = {'a': {'type': 'string'}}
            props.update(extra_in_shared)
            return ({
                'type': 'object',
                'allOf': [ref(version, 'core/shared.json')],
                'properties': {
                    'choice': {'oneOf': [ref(version, 'core/shared.json'), {'type': 'string'}]},
                    'by_key': {'type': 'object', 'additionalProperties': ref(version, 'core/shared.json')},
                },
            }, {'core/shared.json': {'type': 'object', 'properties': props}})
        old_req, old_extra = schema('3.2.2', {})
        new_req, new_extra = schema('3.3.5', {'extra': {'type': 'integer'}})
        bundle, baseline = self.bundles(old_req, new_req, old_extra, new_extra)
        classes = {'core/shared.json:extra': (rg.DROPPABLE, 'x')}
        found = rg.new_request_fields(bundle, self.schemas, baseline, classes=classes)
        self.assertEqual(['by_key{}.extra', 'choice.extra', 'extra'], sorted(found['tools/thing-request.json']))

    def test_a_property_the_baseline_already_had_is_not_new(self):
        obj = {'type': 'object', 'properties': {'a': {'type': 'string'}}}
        bundle, baseline = self.bundles(obj, obj)
        self.assertEqual({}, rg.new_request_fields(bundle, self.schemas, baseline, classes={}))

    def test_recursive_schemas_terminate(self):
        def schema(version):
            return {'type': 'object', 'properties': {'child': ref(version, 'core/node.json')}}, {
                'core/node.json': {'type': 'object', 'properties': {'child': ref(version, 'core/node.json'), 'v': {'type': 'string'}}}}
        old_req, old_extra = schema('3.2.2')
        new_req, new_extra = schema('3.3.5')
        bundle, baseline = self.bundles(old_req, new_req, old_extra, new_extra)
        self.assertEqual({}, rg.new_request_fields(bundle, self.schemas, baseline, classes={}))

    def test_the_pinned_bundle_has_a_class_for_every_new_request_field(self):
        if not (Path(gen.SCRIPT_DIR) / 'media-buy').is_dir():
            self.skipTest('schemas not downloaded')
        found = rg.new_request_fields(rg.Bundle(gen.SCRIPT_DIR), gen.TOOL_SCHEMAS, rg.load_baseline())
        self.assertTrue(found)
        for schema, fields in found.items():
            for path, (key, cls, reason) in fields.items():
                self.assertIn(cls, (rg.DROPPABLE, rg.REFUSED), (schema, path))
                self.assertTrue(reason, (schema, path))

    def test_the_baseline_names_the_tools_it_covers(self):
        baseline = rg.load_baseline()
        self.assertEqual(rg.BASELINE_BUNDLE, baseline['bundle'])
        self.assertEqual(sorted(rg.tool_request_schemas(gen.TOOL_SCHEMAS)), baseline['tools'])


if __name__ == '__main__':
    unittest.main()
