import contextlib
import io
import json
import re
import shutil
import subprocess
import tempfile
import textwrap
import unittest
from collections import OrderedDict
from pathlib import Path
from unittest import mock

import generate


def emit_unformatted_go():
    print('package adcp')
    print('type Test struct {')
    print('Name string `json:"name"`')
    print('}')


def without_descriptions(value):
    if isinstance(value, dict):
        return {
            key: without_descriptions(item)
            for key, item in value.items()
            if key != "description"
        }
    if isinstance(value, list):
        return [without_descriptions(item) for item in value]
    return value


def scalar_or_array_schema(min_items=1, description="Test union"):
    return {
        "description": description,
        "oneOf": [
            {"type": "string"},
            {
                "type": "array",
                "items": {"type": "string"},
                "minItems": min_items,
            },
        ],
    }


class GenerateMainTest(unittest.TestCase):
    def test_main_formats_generated_go(self):
        completed = subprocess.CompletedProcess(
            ["gofmt"],
            0,
            stdout='package adcp\n\ntype Test struct {\n\tName string `json:"name"`\n}\n',
            stderr="",
        )

        with mock.patch.object(generate, "generate", emit_unformatted_go), \
                mock.patch.object(generate.subprocess, "run", return_value=completed):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = generate.main([])

        self.assertEqual(0, rc)
        self.assertIn("\tName string", out.getvalue())

    def test_main_falls_back_when_gofmt_is_missing(self):
        with mock.patch.object(generate, "generate", emit_unformatted_go), \
                mock.patch.object(generate.subprocess, "run", side_effect=OSError("missing")):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = generate.main([])

        self.assertEqual(0, rc)
        self.assertIn("type Test struct {", out.getvalue())

    def test_main_fails_when_gofmt_fails(self):
        err = subprocess.CalledProcessError(1, ["gofmt"], stderr="bad go\n")
        with mock.patch.object(generate, "generate", emit_unformatted_go), \
                mock.patch.object(generate.subprocess, "run", side_effect=err):
            out = io.StringIO()
            err_out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err_out):
                rc = generate.main([])

        self.assertEqual(1, rc)
        self.assertEqual("", out.getvalue())
        self.assertIn("bad go", err_out.getvalue())
        self.assertIn("gofmt failed", err_out.getvalue())


class CommentGenerationTest(unittest.TestCase):
    def test_safe_comment_truncates_at_word_boundary(self):
        comment = generate.safe_comment(
            "Required for travel_time and radius methods.",
            31,
        )

        self.assertEqual("Required for travel_time and", comment)

    def test_safe_comment_collapses_newlines(self):
        comment = generate.safe_comment("Line one.\nLine two.\r\nLine three.", 80)

        self.assertEqual("Line one. Line two. Line three.", comment)

    def test_enum_description_override_avoids_dangling_docs(self):
        src = generate.enum_to_type(
            "ProposalStatus",
            "Lifecycle status of a proposal. This is the per-proposal signal for whether finalization is required before create_media_buy.",
            ["draft", "committed"],
        )

        self.assertIn("// ProposalStatus — Lifecycle status of a proposal.", src)
        self.assertNotIn("whether", src.splitlines()[0])


class UnionHelperGenerationTest(unittest.TestCase):
    def setUp(self):
        self.original_union_schema_types = generate.UNION_SCHEMA_TYPES
        self.original_load_schema_spec = generate.load_schema_spec
        self.original_known_types = generate.KNOWN_TYPES
        generate._reset_will_generate_cache()

    def tearDown(self):
        generate.UNION_SCHEMA_TYPES = self.original_union_schema_types
        generate.load_schema_spec = self.original_load_schema_spec
        generate.KNOWN_TYPES = self.original_known_types
        generate._reset_will_generate_cache()

    def install_union_fixture(self, specs, schemas):
        generate.UNION_SCHEMA_TYPES = OrderedDict([("TestUnion", specs)])

        def load_schema_spec(spec):
            try:
                return schemas[spec]
            except KeyError as exc:
                raise KeyError(spec) from exc

        generate.load_schema_spec = load_schema_spec

    def test_supported_union_schemas_resolves_equivalent_schema_specs(self):
        self.install_union_fixture(
            ("request-a.json#/properties/filter", "request-b.json#/properties/filter"),
            {
                "request-a.json#/properties/filter": scalar_or_array_schema(
                    description="Filter by status. Defaults to active for request A."
                ),
                "request-b.json#/properties/filter": scalar_or_array_schema(
                    description="Filter by status."
                ),
            },
        )

        schemas = generate.supported_union_schemas()

        self.assertEqual(["TestUnion"], list(schemas))
        self.assertEqual("string", generate.scalar_union_go_type(schemas["TestUnion"]))
        self.assertEqual("Filter by status.", schemas["TestUnion"]["description"])

    def test_supported_union_schemas_rejects_broken_pointer(self):
        self.install_union_fixture(
            "request-a.json#/properties/missing",
            {},
        )

        with self.assertRaises(ValueError):
            generate.supported_union_schemas()

    def test_supported_union_schemas_rejects_non_equivalent_element_types(self):
        self.install_union_fixture(
            ("request-a.json#/properties/filter", "request-b.json#/properties/filter"),
            {
                "request-a.json#/properties/filter": scalar_or_array_schema(),
                "request-b.json#/properties/filter": {
                    "oneOf": [
                        {"type": "string"},
                        {"type": "array", "items": {"type": "integer"}, "minItems": 1},
                    ],
                },
            },
        )

        with self.assertRaises(ValueError):
            generate.supported_union_schemas()

    def test_supported_union_schemas_rejects_different_empty_array_constraints(self):
        self.install_union_fixture(
            ("request-a.json#/properties/filter", "request-b.json#/properties/filter"),
            {
                "request-a.json#/properties/filter": scalar_or_array_schema(min_items=1),
                "request-b.json#/properties/filter": scalar_or_array_schema(min_items=0),
            },
        )

        with self.assertRaises(ValueError):
            generate.supported_union_schemas()

    def test_coverage_mode_fails_when_configured_union_is_invalid(self):
        self.install_union_fixture(
            "request-a.json#/properties/missing",
            {},
        )

        with self.assertRaises(ValueError):
            generate.main(["--coverage-max-unreviewed-any", "999"])

    def test_schema_accepts_empty_array_is_defensive_for_non_dict_schema(self):
        self.assertTrue(generate.schema_accepts_empty_array(None))
        self.assertTrue(generate.schema_accepts_empty_array([]))

    def test_scalar_or_array_union_helper_includes_constructor(self):
        src = generate.scalar_or_array_union_to_type("TestUnion", scalar_or_array_schema())

        self.assertIn("func NewTestUnion(values ...string) *TestUnion", src)
        self.assertIn("It returns nil when called with no values", src)
        self.assertIn("triggering a MarshalJSON error on a schema-invalid empty array", src)
        self.assertIn("if len(values) == 0", src)
        self.assertIn("return nil", src)

    def test_scalar_or_array_union_helper_documents_empty_accepting_constructor(self):
        src = generate.scalar_or_array_union_to_type("TestUnion", scalar_or_array_schema(min_items=0))

        self.assertIn("func NewTestUnion(values ...string) *TestUnion", src)
        self.assertIn("Use nil instead of NewTestUnion() when an optional field should be omitted.", src)
        self.assertIn("NewTestUnion() returns a non-nil empty slice pointer that marshals as [].", src)
        self.assertIn("v := append(TestUnion{}, values...)", src)
        self.assertNotIn("if len(values) == 0", src)

    @unittest.skipUnless(shutil.which("go"), "go command not found")
    def test_empty_accepting_constructor_marshal_runtime(self):
        generated = generate.scalar_or_array_union_to_type("TestUnion", scalar_or_array_schema(min_items=0))
        source = textwrap.dedent(f"""
            package uniontest

            import (
                "encoding/json"
                "fmt"
                "testing"
            )

            {generated}

            func TestEmptyConstructorMarshalsArray(t *testing.T) {{
                got := NewTestUnion()
                if got == nil {{
                    t.Fatal("NewTestUnion() returned nil")
                }}
                raw, err := json.Marshal(got)
                if err != nil {{
                    t.Fatalf("marshal empty test union: %v", err)
                }}
                if string(raw) != "[]" {{
                    t.Fatalf("empty constructor marshaled %s, want []", raw)
                }}
            }}
        """)
        with tempfile.TemporaryDirectory() as tmp:
            with open(f"{tmp}/go.mod", "w") as f:
                f.write("module uniontest\n\ngo 1.22\n")
            with open(f"{tmp}/union_test.go", "w") as f:
                f.write(source)
            subprocess.run(["go", "test", "."], cwd=tmp, check=True)


class EnumGenerationTest(unittest.TestCase):
    def setUp(self):
        self.original_inline_enum_types = generate.INLINE_ENUM_TYPES
        self.original_load_schema_spec = generate.load_schema_spec

    def tearDown(self):
        generate.INLINE_ENUM_TYPES = self.original_inline_enum_types
        generate.load_schema_spec = self.original_load_schema_spec

    def test_enum_helpers_are_opt_in_and_do_not_echo_rejected_value(self):
        src = generate.enum_to_type("TestStatus", "Test enum", ["active", "pending-start"])

        self.assertIn("type TestStatus = string", src)
        self.assertIn('TestStatusActive TestStatus = "active"', src)
        self.assertIn('TestStatusPendingStart TestStatus = "pending-start"', src)
        self.assertIn("KnownTestStatusValues returns the current schema-defined values", src)
        self.assertIn("func KnownTestStatusValues() []TestStatus", src)
        self.assertIn("return []TestStatus{TestStatusActive, TestStatusPendingStart}", src)
        self.assertIn("opt-in strict helper; JSON unmarshalling preserves unknown values", src)
        self.assertIn("func IsKnownTestStatus(v TestStatus) bool", src)
        self.assertIn("case TestStatusActive, TestStatusPendingStart:", src)
        self.assertIn("func ParseTestStatus(s string) (TestStatus, error)", src)
        self.assertIn('fmt.Errorf("unknown TestStatus value")', src)
        self.assertNotIn("%q", src)

    def test_enum_members_rejects_values_without_unique_go_constants(self):
        with self.assertRaises(ValueError):
            generate.enum_members("TestStatus", ["foo-bar", "foo_bar"])

        with self.assertRaises(ValueError):
            generate.enum_members("TestStatus", [""])

        with self.assertRaises(ValueError):
            generate.enum_members("TestStatus", ["active", 1])

    def test_generate_enums_includes_inline_optimization_metric_helpers(self):
        src = generate.generate_enums()

        self.assertIn("type OptimizationMetric = string", src)
        self.assertIn('OptimizationMetricClicks OptimizationMetric = "clicks"', src)
        self.assertIn("func KnownOptimizationMetricValues() []OptimizationMetric", src)
        self.assertIn("func IsKnownOptimizationMetric(v OptimizationMetric) bool", src)
        schema = generate.load_inline_enum_schema(generate.INLINE_ENUM_TYPES["OptimizationMetric"])
        for value in schema["enum"]:
            const_name = "OptimizationMetric" + generate.pascal_case(value)
            self.assertIn(f'{const_name} OptimizationMetric = "{value}"', src)

    def test_generate_enums_resolves_inline_enum_by_kind(self):
        generate.INLINE_ENUM_TYPES = OrderedDict([
            (
                "TestInlineEnum",
                {
                    "schema": "test.json",
                    "one_of_kind": "metric",
                    "property": "value",
                },
            ),
        ])

        requested = []

        def load_schema_spec(spec):
            # Any other spec is a flat-union response composing the envelope.
            if spec != "test.json":
                return self.original_load_schema_spec(spec)
            requested.append(spec)
            return {
                "oneOf": [
                    {
                        "properties": {
                            "kind": {"const": "event"},
                            "value": {"enum": ["wrong"]},
                        },
                    },
                    {
                        "properties": {
                            "kind": {"const": "metric"},
                            "value": {"enum": ["right"]},
                        },
                    },
                ],
            }

        generate.load_schema_spec = load_schema_spec

        src = generate.generate_enums()
        self.assertEqual(["test.json"], requested)
        self.assertIn('TestInlineEnumRight TestInlineEnum = "right"', src)
        self.assertNotIn("TestInlineEnumWrong", src)

    def test_generate_enums_rejects_duplicate_inline_enum_name(self):
        generate.INLINE_ENUM_TYPES = OrderedDict([
            (
                "MediaBuyStatus",
                {
                    "schema": "test.json",
                    "one_of_kind": "metric",
                    "property": "value",
                },
            ),
        ])

        def load_schema_spec(spec):
            self.assertEqual("test.json", spec)
            return {
                "oneOf": [
                    {
                        "properties": {
                            "kind": {"const": "metric"},
                            "value": {"enum": ["x"]},
                        },
                    },
                ],
            }

        generate.load_schema_spec = load_schema_spec

        with self.assertRaisesRegex(ValueError, "duplicate enum type MediaBuyStatus"):
            generate.generate_enums(_seen={"MediaBuyStatus": "enums/media-buy-status.json"})

    def test_generate_enums_requires_inline_enum_values(self):
        generate.INLINE_ENUM_TYPES = OrderedDict([
            (
                "TestInlineEnum",
                {
                    "schema": "test.json",
                    "one_of_kind": "metric",
                    "property": "value",
                },
            ),
        ])

        def load_schema_spec(spec):
            self.assertEqual("test.json", spec)
            return {
                "oneOf": [
                    {
                        "properties": {
                            "kind": {"const": "metric"},
                            "value": {"type": "string"},
                        },
                    },
                ],
            }

        generate.load_schema_spec = load_schema_spec

        with self.assertRaisesRegex(ValueError, "no longer defines enum values"):
            generate.generate_enums()

    def test_generate_enums_rejects_duplicate_inline_kind_matches(self):
        generate.INLINE_ENUM_TYPES = OrderedDict([
            (
                "TestInlineEnum",
                {
                    "schema": "test.json",
                    "one_of_kind": "metric",
                    "property": "value",
                },
            ),
        ])

        def load_schema_spec(spec):
            self.assertEqual("test.json", spec)
            return {
                "oneOf": [
                    {
                        "properties": {
                            "kind": {"const": "metric"},
                            "value": {"enum": ["first"]},
                        },
                    },
                    {
                        "properties": {
                            "kind": {"const": "metric"},
                            "value": {"enum": ["second"]},
                        },
                    },
                ],
            }

        generate.load_schema_spec = load_schema_spec

        with self.assertRaisesRegex(ValueError, "matched multiple oneOf branches"):
            generate.generate_enums()

    def test_generate_enums_rejects_unmatched_inline_kind(self):
        generate.INLINE_ENUM_TYPES = OrderedDict([
            (
                "TestInlineEnum",
                {
                    "schema": "test.json",
                    "one_of_kind": "metric",
                    "property": "value",
                },
            ),
        ])

        def load_schema_spec(spec):
            self.assertEqual("test.json", spec)
            return {
                "oneOf": [
                    {
                        "properties": {
                            "kind": {"const": "event"},
                            "value": {"enum": ["wrong"]},
                        },
                    },
                ],
            }

        generate.load_schema_spec = load_schema_spec

        with self.assertRaisesRegex(
            ValueError,
            r"INLINE_ENUM_TYPES\['TestInlineEnum'\].*did not match a oneOf branch",
        ):
            generate.generate_enums()

    def test_generate_enums_does_not_match_single_value_enum_discriminator(self):
        generate.INLINE_ENUM_TYPES = OrderedDict([
            (
                "TestInlineEnum",
                {
                    "schema": "test.json",
                    "one_of_kind": "metric",
                    "property": "value",
                },
            ),
        ])

        def load_schema_spec(spec):
            self.assertEqual("test.json", spec)
            return {
                "oneOf": [
                    {
                        "properties": {
                            "kind": {"enum": ["metric"]},
                            "value": {"enum": ["x"]},
                        },
                    },
                ],
            }

        generate.load_schema_spec = load_schema_spec

        with self.assertRaisesRegex(
            ValueError,
            r"INLINE_ENUM_TYPES\['TestInlineEnum'\].*did not match a oneOf branch",
        ):
            generate.generate_enums()

    @unittest.skipUnless(shutil.which("go"), "go command not found")
    def test_enum_helpers_runtime(self):
        generated = generate.enum_to_type("TestStatus", "Test enum", ["active", "paused"])
        source = textwrap.dedent(f"""
            package enumtest

            import (
                "fmt"
                "testing"
            )

            {generated}

            func TestEnumHelpers(t *testing.T) {{
                values := KnownTestStatusValues()
                if len(values) != 2 || values[0] != TestStatusActive || values[1] != TestStatusPaused {{
                    t.Fatalf("known values = %#v", values)
                }}
                if !IsKnownTestStatus(TestStatusActive) {{
                    t.Fatal("active should be known")
                }}
                if IsKnownTestStatus(TestStatus("future_status")) {{
                    t.Fatal("future_status should not be known")
                }}
                parsed, err := ParseTestStatus("paused")
                if err != nil {{
                    t.Fatalf("parse known value: %v", err)
                }}
                if parsed != TestStatusPaused {{
                    t.Fatalf("parsed = %q", parsed)
                }}
                if _, err := ParseTestStatus("future_status"); err == nil {{
                    t.Fatal("parse unknown value succeeded")
                }} else if got := err.Error(); got != "unknown TestStatus value" {{
                    t.Fatalf("parse unknown error = %q", got)
                }}
            }}
        """)
        with tempfile.TemporaryDirectory() as tmp:
            with open(f"{tmp}/go.mod", "w") as f:
                f.write("module enumtest\n\ngo 1.22\n")
            with open(f"{tmp}/enum_test.go", "w") as f:
                f.write(source)
            subprocess.run(["go", "test", "."], cwd=tmp, check=True)


class StructGenerationTest(unittest.TestCase):
    def test_deprecated_property_emits_go_deprecation_comment(self):
        schema = {
            "type": "object",
            "properties": OrderedDict(
                [
                    (
                        "status",
                        {
                            "type": "string",
                            "description": "Deprecated: Use media_buy_status instead.",
                            "deprecated": True,
                        },
                    )
                ]
            ),
        }

        got = generate.schema_to_struct("CreateMediaBuySuccess", schema)

        self.assertIn(
            "\t// Deprecated: Use media_buy_status instead.\n"
            "\tStatus string `json:\"status,omitempty\"` // Deprecated: Use media_buy_status instead.",
            got,
        )

    def test_deprecated_property_without_description_emits_fallback_comment(self):
        schema = {
            "type": "object",
            "properties": OrderedDict(
                [
                    (
                        "legacy_id",
                        {
                            "type": "string",
                            "deprecated": True,
                        },
                    )
                ]
            ),
        }

        got = generate.schema_to_struct("DeprecatedFallback", schema)

        self.assertIn(
            "\t// Deprecated: This field is deprecated.\n"
            "\tLegacyID string `json:\"legacy_id,omitempty\"`",
            got,
        )


class TopLevelUnionGenerationTest(unittest.TestCase):
    def test_union_interface_uses_generated_variant_markers(self):
        schema = {
            "oneOf": [
                {
                    "title": "TestSuccess",
                    "type": "object",
                    "properties": {"success": {"type": "boolean"}},
                },
                {
                    "title": "TestError",
                    "type": "object",
                    "properties": {"errors": {"type": "array", "items": {}}},
                },
            ],
        }

        interface_src = generate.union_interface_to_type("TestResponse", schema)
        marker_src = generate.union_marker_methods("TestResponse", schema)

        self.assertIn("type TestResponse interface", interface_src)
        self.assertIn("\tisTestResponse()", interface_src)
        self.assertNotIn("type TestResponse = any", interface_src)
        self.assertIn("func (TestSuccess) isTestResponse() {}", marker_src)
        self.assertIn("func (TestError) isTestResponse() {}", marker_src)

    def test_union_interface_rejects_unnamed_or_nonstruct_branches(self):
        with self.assertRaisesRegex(ValueError, "branch 0 must have a title"):
            generate.union_interface_to_type(
                "TestResponse",
                {"oneOf": [{"type": "object", "properties": {"ok": {"type": "boolean"}}}]},
                "test/test-response.json",
            )

        with self.assertRaisesRegex(ValueError, "must define object properties"):
            generate.union_interface_to_type(
                "TestResponse",
                {"oneOf": [{"title": "TestSuccess", "type": "string"}]},
                "test/test-response.json",
            )

        with self.assertRaisesRegex(ValueError, "repeats variant TestSuccess"):
            generate.union_interface_to_type(
                "TestResponse",
                {
                    "oneOf": [
                        {
                            "title": "TestSuccess",
                            "type": "object",
                            "properties": {"ok": {"type": "boolean"}},
                        },
                        {
                            "title": "TestSuccess",
                            "type": "object",
                            "properties": {"message": {"type": "string"}},
                        },
                    ],
                },
                "test/test-response.json",
            )

    def test_top_level_tool_union_generation_is_response_only(self):
        schema = {
            "oneOf": [
                {
                    "title": "TestSuccess",
                    "type": "object",
                    "properties": {"success": {"type": "boolean"}},
                },
            ],
        }

        self.assertEqual(
            ["TestSuccess"],
            generate.validate_top_level_tool_union(
                "TestResponse",
                schema,
                "test/test-response.json",
            ),
        )
        with self.assertRaisesRegex(ValueError, "top-level tool oneOf request"):
            generate.validate_top_level_tool_union(
                "TestRequest",
                schema,
                "test/test-request.json",
            )

    @unittest.skipUnless(shutil.which("go"), "go command not found")
    def test_union_interface_runtime_accepts_values_and_pointers(self):
        schema = {
            "oneOf": [
                {
                    "title": "TestSuccess",
                    "type": "object",
                    "properties": {"success": {"type": "boolean"}},
                },
                {
                    "title": "TestError",
                    "type": "object",
                    "properties": {"message": {"type": "string"}},
                },
            ],
        }
        generated = "\n".join([
            generate.union_interface_to_type("TestResponse", schema),
            generate.schema_to_struct("TestSuccess", schema["oneOf"][0]),
            generate.schema_to_struct("TestError", schema["oneOf"][1]),
            generate.union_marker_methods("TestResponse", schema),
        ])
        source = textwrap.dedent(f"""
            package uniontest

            import "testing"

            {generated}

            func TestUnionInterface(t *testing.T) {{
                var _ TestResponse = TestSuccess{{}}
                var _ TestResponse = &TestSuccess{{}}
                var _ TestResponse = TestError{{}}
                var _ TestResponse = &TestError{{}}
            }}
        """)
        with tempfile.TemporaryDirectory() as tmp:
            with open(f"{tmp}/go.mod", "w") as f:
                f.write("module uniontest\n\ngo 1.22\n")
            with open(f"{tmp}/union_test.go", "w") as f:
                f.write(source)
            subprocess.run(["go", "test", "."], cwd=tmp, check=True)


class OptimizationGoalSchemaTest(unittest.TestCase):
    def setUp(self):
        self.schema = generate.load_schema("core/optimization-goal.json")

    def test_cost_per_target_branches_stay_structurally_equivalent(self):
        metric_cost_per = generate.json_pointer_get(
            self.schema,
            "/oneOf/0/properties/target/oneOf/0",
        )
        event_cost_per = generate.json_pointer_get(
            self.schema,
            "/oneOf/1/properties/target/oneOf/0",
        )

        self.assertEqual(
            without_descriptions(metric_cost_per),
            without_descriptions(event_cost_per),
        )

    def test_target_branches_allow_additive_fields(self):
        metric_target = generate.json_pointer_get(
            self.schema,
            "/oneOf/0/properties/target",
        )
        event_target = generate.json_pointer_get(
            self.schema,
            "/oneOf/1/properties/target",
        )
        self.assertEqual(2, len(metric_target["oneOf"]))
        self.assertEqual(3, len(event_target["oneOf"]))

        target_branch_pointers = [
            "/oneOf/0/properties/target/oneOf/0",
            "/oneOf/0/properties/target/oneOf/1",
            "/oneOf/1/properties/target/oneOf/0",
            "/oneOf/1/properties/target/oneOf/1",
            "/oneOf/1/properties/target/oneOf/2",
        ]
        for pointer in target_branch_pointers:
            with self.subTest(pointer=pointer):
                target_branch = generate.json_pointer_get(self.schema, pointer)
                self.assertIs(
                    True,
                    target_branch.get("additionalProperties"),
                    f"{pointer} must allow additive fields while the Go target variant preserves Extra",
                )

    def test_optional_numeric_policy_for_optimization_goal_fields(self):
        event_source = generate.json_pointer_get(
            self.schema,
            "/oneOf/1/properties/event_sources/items",
        )
        value_factor_type, _ = generate.field_go_type_info(
            "OptimizationGoalEventSource",
            "value_factor",
            event_source["properties"]["value_factor"],
            set(event_source.get("required", [])),
        )
        self.assertEqual("*float64", value_factor_type)

        metric_goal = generate.json_pointer_get(self.schema, "/oneOf/0")
        view_duration_type, _ = generate.field_go_type_info(
            "OptimizationGoal",
            "view_duration_seconds",
            metric_goal["properties"]["view_duration_seconds"],
            set(metric_goal.get("required", [])),
        )
        self.assertEqual("float64", view_duration_type)


class OptionalNumericPolicyTest(unittest.TestCase):
    def assert_field_type(self, schema_path, type_name, json_name, want):
        schema = generate.load_schema(schema_path)
        prop = generate.schema_properties(schema)[json_name]
        required_set = generate.schema_required_names(schema)

        go_type, _ = generate.field_go_type_info(
            type_name,
            json_name,
            prop,
            required_set,
        )

        self.assertEqual(want, go_type)

    def test_zero_valid_optional_numeric_fields_use_pointers(self):
        self.assert_field_type(
            "core/creative-asset.json",
            "CreativeAsset",
            "weight",
            "*float64",
        )
        targeting = generate.load_schema("core/targeting.json")
        keyword_target = generate.json_pointer_get(
            targeting,
            "/properties/keyword_targets/items",
        )
        bid_price_type, _ = generate.field_go_type_info(
            "KeywordTarget",
            "bid_price",
            keyword_target["properties"]["bid_price"],
            set(keyword_target.get("required", [])),
        )
        self.assertEqual("*float64", bid_price_type)
        self.assert_field_type(
            "core/audience-selector.json",
            "AudienceSelector",
            "min_value",
            "*float64",
        )
        self.assert_field_type(
            "core/audience-selector.json",
            "AudienceSelector",
            "max_value",
            "*float64",
        )
        self.assert_field_type(
            "core/forecast-point.json",
            "ForecastPoint",
            "budget",
            "*float64",
        )
        self.assert_field_type(
            "media-buy/package-request.json",
            "PackageInput",
            "bid_price",
            "*float64",
        )
        self.assert_field_type(
            "media-buy/package-request.json",
            "PackageInput",
            "impressions",
            "*float64",
        )
        self.assert_field_type(
            "media-buy/package-update.json",
            "PackageUpdate",
            "budget",
            "*float64",
        )
        self.assert_field_type(
            "media-buy/package-update.json",
            "PackageUpdate",
            "bid_price",
            "*float64",
        )
        self.assert_field_type(
            "media-buy/package-update.json",
            "PackageUpdate",
            "impressions",
            "*float64",
        )
        package_update = generate.load_schema("media-buy/package-update.json")
        keyword_add = generate.json_pointer_get(
            package_update,
            "/properties/keyword_targets_add/items",
        )
        bid_price_type, _ = generate.field_go_type_info(
            "KeywordTargetUpdate",
            "bid_price",
            keyword_add["properties"]["bid_price"],
            set(keyword_add.get("required", [])),
        )
        self.assertEqual("*float64", bid_price_type)


class InlineObjectGenerationTest(unittest.TestCase):
    def assert_field_type(self, schema_path, type_name, json_name, want):
        schema = generate.load_schema(schema_path)
        prop = generate.schema_properties(schema)[json_name]
        required_set = generate.schema_required_names(schema)

        go_type, reason = generate.field_go_type_info(
            type_name,
            json_name,
            prop,
            required_set,
        )

        self.assertEqual(want, go_type)
        self.assertIsNone(reason)

    def test_low_risk_inline_objects_are_typed(self):
        self.assert_field_type(
            "creative/list-creatives-request.json",
            "ListCreativesRequest",
            "sort",
            "*ListCreativesSort",
        )
        self.assert_field_type(
            "content-standards/artifact-webhook-payload.json",
            "ArtifactWebhookPayload",
            "pagination",
            "*ArtifactWebhookPagination",
        )
        self.assert_field_type(
            "content-standards/artifact-webhook-payload.json",
            "ArtifactWebhookPayload",
            "artifacts",
            "[]ArtifactWebhookArtifact",
        )
        compliance_request = generate.load_schema("compliance/comply-test-controller-request.json")
        params_type, params_reason = generate.field_go_type_info(
            "ComplyTestControllerRequest",
            "params",
            compliance_request["properties"]["params"],
            generate.schema_required_names(compliance_request),
        )
        self.assertEqual("map[string]any", params_type)
        self.assertEqual("inline_type_hint", params_reason)
        self.assert_field_type(
            "core/performance-feedback.json",
            "PerformanceFeedback",
            "measurement_period",
            "DatetimeRange",
        )
        self.assert_field_type(
            "core/planned-delivery.json",
            "PlannedDelivery",
            "geo",
            "*PlannedDeliveryGeo",
        )
        self.assert_field_type(
            "core/account.json",
            "Account",
            "setup",
            "*AccountSetup",
        )
        self.assert_field_type(
            "core/creative-brief.json",
            "CreativeBrief",
            "messaging",
            "*CreativeBriefMessaging",
        )
        self.assert_field_type(
            "core/creative-brief.json",
            "CreativeBrief",
            "compliance",
            "*CreativeBriefCompliance",
        )
        self.assert_field_type(
            "core/event-custom-data.json",
            "EventCustomData",
            "contents",
            "[]EventContentItem",
        )
        self.assert_field_type(
            "governance/policy-category-definition.json",
            "PolicyCategoryDefinition",
            "regulatory_frameworks",
            "[]PolicyRegulatoryFramework",
        )
        self.assert_field_type(
            "core/format.json",
            "CreativeFormat",
            "supported_macros",
            "[]string",
        )
        self.assert_field_type(
            "core/user-match.json",
            "UserMatch",
            "uids",
            "[]UserMatchUID",
        )
        self.assert_field_type(
            "bundled/media-buy/get-products-request.json",
            "GetProductsRequest",
            "filters",
            "*ProductFilters",
        )
        self.assert_field_type(
            "core/product-filters.json",
            "ProductFilters",
            "budget_range",
            "*ProductFilterBudgetRange",
        )
        self.assert_field_type(
            "core/product-filters.json",
            "ProductFilters",
            "signal_targeting",
            "[]SignalTargeting",
        )
        self.assert_field_type(
            "core/product-filters.json",
            "ProductFilters",
            "geo_proximity",
            "[]ProductFilterGeoProximity",
        )
        self.assert_field_type(
            "core/targeting.json",
            "Targeting",
            "geo_proximity",
            "[]GeoProximityTarget",
        )
        self.assert_field_type(
            "creative/preview-creative-request.json",
            "PreviewCreativeRequest",
            "inputs",
            "[]PreviewCreativeInput",
        )
        self.assert_field_type(
            "creative/preview-creative-request.json",
            "PreviewCreativeRequest",
            "requests",
            "[]PreviewCreativeBatchRequest",
        )
        forced_success_schema = generate.load_schema_spec(
            "compliance/comply-test-controller-response.json#/oneOf/3",
        )
        forced_type, reason = generate.field_go_type_info(
            "ForcedDirectiveSuccess",
            "forced",
            generate.schema_properties(forced_success_schema)["forced"],
            generate.schema_required_names(forced_success_schema),
        )
        self.assertEqual("ForcedDirective", forced_type)
        self.assertIsNone(reason)
        self.assert_field_type(
            "core/signal-targeting.json",
            "SignalTargeting",
            "min_value",
            "*float64",
        )
        self.assert_field_type(
            "core/signal-targeting.json",
            "SignalTargeting",
            "max_value",
            "*float64",
        )
        self.assert_field_type(
            "governance/check-governance-request.json",
            "CheckGovernanceRequest",
            "delivery_metrics",
            "*GovernanceDeliveryMetrics",
        )
        self.assert_field_type(
            "governance/report-plan-outcome-request.json",
            "ReportPlanOutcomeRequest",
            "seller_response",
            "*ReportPlanOutcomeSellerResponse",
        )
        self.assert_field_type(
            "governance/report-plan-outcome-request.json",
            "ReportPlanOutcomeRequest",
            "delivery",
            "*ReportPlanOutcomeDelivery",
        )
        self.assert_field_type(
            "governance/report-plan-outcome-request.json",
            "ReportPlanOutcomeRequest",
            "error",
            "*ReportPlanOutcomeError",
        )
        self.assert_field_type(
            "governance/report-plan-outcome-response.json",
            "ReportPlanOutcomeResponse",
            "plan_summary",
            "*ReportPlanOutcomePlanSummary",
        )
        self.assert_field_type(
            "governance/policy-entry.json",
            "PolicyEntry",
            "exemplars",
            "*PolicyExemplars",
        )
        self.assert_field_type(
            "media-buy/get-products-response.json",
            "GetProductsResponse",
            "incomplete",
            "[]GetProductsIncompleteItem",
        )
        self.assert_field_type(
            "governance/sync-plans-response.json",
            "SyncPlansResponse",
            "plans",
            "[]SyncPlansPlan",
        )
        self.assert_field_type(
            "governance/check-governance-response.json",
            "CheckGovernanceResponse",
            "findings",
            "[]CheckGovernanceFinding",
        )
        self.assert_field_type(
            "governance/report-plan-outcome-response.json",
            "ReportPlanOutcomeResponse",
            "findings",
            "[]ReportPlanOutcomeFinding",
        )
        self.assert_field_type(
            "governance/check-governance-response.json",
            "CheckGovernanceResponse",
            "conditions",
            "[]CheckGovernanceCondition",
        )
        self.assert_field_type(
            "governance/get-plan-audit-logs-response.json",
            "GetPlanAuditLogsResponse",
            "plans",
            "[]PlanAuditLog",
        )

    def test_required_features_hint_matches_open_mixed_feature_bag_schema(self):
        filters_schema = generate.load_schema("core/product-filters.json")
        required_features = filters_schema["properties"]["required_features"]
        features_path = generate.ref_to_schema_path(required_features["$ref"])

        self.assertEqual("core/media-buy-features.json", features_path)

        features_schema = generate.load_schema(features_path)
        self.assertEqual("object", features_schema.get("type"))
        self.assertEqual({"type": "boolean"}, features_schema.get("additionalProperties"))
        self.assertIn("allOf", features_schema["properties"]["bidding_policy"])

        filters_generated = generate.schema_to_struct("ProductFilters", filters_schema)
        self.assertIn(
            "RequiredFeatures map[string]any `json:\"required_features,omitempty\"`",
            filters_generated,
        )

    def test_governance_finding_schema_assumptions_match_go_hints(self):
        severity_specs = [
            (
                "CheckGovernanceFinding",
                "governance/check-governance-response.json#/properties/findings/items",
            ),
            (
                "ReportPlanOutcomeFinding",
                "governance/report-plan-outcome-response.json#/properties/findings/items",
            ),
        ]
        for type_name, schema_spec in severity_specs:
            with self.subTest(type=type_name):
                schema = generate.load_schema_spec(schema_spec)
                prop = schema["properties"]["severity"]
                self.assertEqual(
                    "enums/escalation-severity.json",
                    generate.ref_to_schema_path(prop["$ref"]),
                    (
                        f"{schema_spec}/properties/severity must keep resolving "
                        "to EscalationSeverity; update Go typing, migration docs, "
                        "or protocol schema if this changes"
                    ),
                )
                go_type, reason = generate.field_go_type_info(
                    type_name,
                    "severity",
                    prop,
                    generate.schema_required_names(schema),
                )
                self.assertEqual("EscalationSeverity", go_type)
                self.assertIsNone(reason)

        check_schema_spec = (
            "governance/check-governance-response.json#/properties/findings/items"
        )
        check_schema = generate.load_schema_spec(check_schema_spec)
        confidence = check_schema["properties"]["confidence"]
        self.assertEqual(
            "number",
            confidence.get("type"),
            (
                f"{check_schema_spec}/properties/confidence must stay numeric; "
                "update Go typing, migration docs, or protocol schema if this changes"
            ),
        )
        self.assertEqual(
            0,
            confidence.get("minimum"),
            (
                f"{check_schema_spec}/properties/confidence must keep inclusive "
                "minimum 0; update Go typing, migration docs, or protocol schema "
                "if this changes"
            ),
        )
        self.assertEqual(
            1,
            confidence.get("maximum"),
            (
                f"{check_schema_spec}/properties/confidence must keep inclusive "
                "maximum 1; update Go typing, migration docs, or protocol schema "
                "if this changes"
            ),
        )
        self.assertNotIn("exclusiveMinimum", confidence)
        self.assertNotIn("exclusiveMaximum", confidence)
        go_type, reason = generate.field_go_type_info(
            "CheckGovernanceFinding",
            "confidence",
            confidence,
            generate.schema_required_names(check_schema),
        )
        self.assertEqual("*float64", go_type)
        self.assertIsNone(reason)

    def test_inline_object_structs_are_generated_from_schema_pointers(self):
        sort_schema = generate.load_schema_spec(
            "creative/list-creatives-request.json#/properties/sort",
        )
        sort_generated = generate.schema_to_struct("ListCreativesSort", sort_schema)
        self.assertIn("Field CreativeSortField `json:\"field,omitempty\"`", sort_generated)
        self.assertIn("Direction SortDirection `json:\"direction,omitempty\"`", sort_generated)

        pagination_schema = generate.load_schema_spec(
            "content-standards/artifact-webhook-payload.json#/properties/pagination",
        )
        pagination_generated = generate.schema_to_struct(
            "ArtifactWebhookPagination",
            pagination_schema,
        )
        self.assertIn("TotalArtifacts int `json:\"total_artifacts,omitempty\"`", pagination_generated)
        self.assertIn("BatchNumber int `json:\"batch_number,omitempty\"`", pagination_generated)
        self.assertIn("TotalBatches int `json:\"total_batches,omitempty\"`", pagination_generated)

        geo_schema = generate.load_schema_spec(
            "core/planned-delivery.json#/properties/geo",
        )
        geo_generated = generate.schema_to_struct("PlannedDeliveryGeo", geo_schema)
        self.assertIn("Countries []string `json:\"countries,omitempty\"`", geo_generated)
        self.assertIn("Regions []string `json:\"regions,omitempty\"`", geo_generated)

        messaging_schema = generate.load_schema_spec(
            "core/creative-brief.json#/properties/messaging",
        )
        messaging_generated = generate.schema_to_struct(
            "CreativeBriefMessaging",
            messaging_schema,
        )
        self.assertIn("Headline string `json:\"headline,omitempty\"`", messaging_generated)
        self.assertIn("Tagline string `json:\"tagline,omitempty\"`", messaging_generated)
        self.assertIn("CTA string `json:\"cta,omitempty\"`", messaging_generated)
        self.assertIn("KeyMessages []string `json:\"key_messages,omitempty\"`", messaging_generated)

        compliance_schema = generate.load_schema_spec(
            "core/creative-brief.json#/properties/compliance",
        )
        compliance_generated = generate.schema_to_struct(
            "CreativeBriefCompliance",
            compliance_schema,
        )
        self.assertIn(
            "RequiredDisclosures []CreativeBriefDisclosure `json:\"required_disclosures,omitempty\"`",
            compliance_generated,
        )
        self.assertIn(
            "ProhibitedClaims []string `json:\"prohibited_claims,omitempty\"`",
            compliance_generated,
        )

        disclosure_schema = generate.load_schema_spec(
            "core/creative-brief.json#/properties/compliance"
            "/properties/required_disclosures/items",
        )
        disclosure_generated = generate.schema_to_struct(
            "CreativeBriefDisclosure",
            disclosure_schema,
        )
        self.assertIn("Text string `json:\"text\"`", disclosure_generated)
        self.assertIn(
            "Jurisdictions []string `json:\"jurisdictions,omitempty\"`",
            disclosure_generated,
        )
        self.assertIn(
            "Persistence DisclosurePersistence `json:\"persistence,omitempty\"`",
            disclosure_generated,
        )

        event_item_schema = generate.load_schema_spec(
            "core/event-custom-data.json#/properties/contents/items",
        )
        event_item_generated = generate.schema_to_struct(
            "EventContentItem",
            event_item_schema,
        )
        self.assertIn("ID string `json:\"id\"`", event_item_generated)
        self.assertIn("Quantity int `json:\"quantity,omitempty\"`", event_item_generated)
        self.assertIn("Price float64 `json:\"price,omitempty\"`", event_item_generated)

        framework_schema = generate.load_schema_spec(
            "governance/policy-category-definition.json"
            "#/properties/regulatory_frameworks/items",
        )
        framework_generated = generate.schema_to_struct(
            "PolicyRegulatoryFramework",
            framework_schema,
        )
        self.assertIn("Name string `json:\"name\"`", framework_generated)
        self.assertIn("Summary string `json:\"summary\"`", framework_generated)
        self.assertIn("PolicyIDs []string `json:\"policy_ids,omitempty\"`", framework_generated)

        uid_schema = generate.load_schema_spec(
            "core/user-match.json#/properties/uids/items",
        )
        uid_generated = generate.schema_to_struct("UserMatchUID", uid_schema)
        self.assertIn("Type UIDType `json:\"type\"`", uid_generated)
        self.assertIn("Value string `json:\"value\"`", uid_generated)

        filters_schema = generate.load_schema("core/product-filters.json")
        filters_generated = generate.schema_to_struct("ProductFilters", filters_schema)
        self.assertIn(
            "BudgetRange *ProductFilterBudgetRange `json:\"budget_range,omitempty\"`",
            filters_generated,
        )
        self.assertIn(
            "RequiredFeatures map[string]any `json:\"required_features,omitempty\"`",
            filters_generated,
        )
        self.assertIn(
            "SignalTargeting []SignalTargeting `json:\"signal_targeting,omitempty\"`",
            filters_generated,
        )
        self.assertIn(
            "GeoProximity []ProductFilterGeoProximity `json:\"geo_proximity,omitempty\"`",
            filters_generated,
        )

        budget_schema = generate.load_schema_spec(
            "core/product-filters.json#/properties/budget_range",
        )
        budget_generated = generate.schema_to_struct(
            "ProductFilterBudgetRange",
            budget_schema,
        )
        self.assertIn("Min *float64 `json:\"min,omitempty\"`", budget_generated)
        self.assertIn("Max *float64 `json:\"max,omitempty\"`", budget_generated)
        self.assertIn("Currency string `json:\"currency\"`", budget_generated)

        proximity_schema = generate.load_schema_spec(
            "core/product-filters.json#/properties/geo_proximity/items",
        )
        proximity_generated = generate.schema_to_struct(
            "ProductFilterGeoProximity",
            proximity_schema,
        )
        self.assertIn("Lat *float64 `json:\"lat,omitempty\"`", proximity_generated)
        self.assertIn("Lng *float64 `json:\"lng,omitempty\"`", proximity_generated)
        self.assertIn(
            "TravelTime *ProductFilterTravelTime `json:\"travel_time,omitempty\"`",
            proximity_generated,
        )
        self.assertIn(
            "Geometry *ProductFilterGeometry `json:\"geometry,omitempty\"`",
            proximity_generated,
        )

        geometry_schema = generate.load_schema_spec(
            "core/product-filters.json#/properties/geo_proximity/items/properties/geometry",
        )
        geometry_generated = generate.schema_to_struct(
            "ProductFilterGeometry",
            geometry_schema,
        )
        self.assertIn("Type string `json:\"type\"`", geometry_generated)
        self.assertIn("Coordinates []any `json:\"coordinates\"`", geometry_generated)

        targeting_proximity_schema = generate.load_schema_spec(
            "core/targeting.json#/properties/geo_proximity/items",
        )
        targeting_proximity_generated = generate.schema_to_struct(
            "GeoProximityTarget",
            targeting_proximity_schema,
        )
        self.assertIn("Lat *float64 `json:\"lat,omitempty\"`", targeting_proximity_generated)
        self.assertIn("Lng *float64 `json:\"lng,omitempty\"`", targeting_proximity_generated)
        self.assertIn(
            "TravelTime *GeoProximityTravelTime `json:\"travel_time,omitempty\"`",
            targeting_proximity_generated,
        )
        self.assertIn(
            "Geometry *GeoProximityGeometry `json:\"geometry,omitempty\"`",
            targeting_proximity_generated,
        )
        self.assertIn("Ext any `json:\"ext,omitempty\"`", targeting_proximity_generated)

        targeting_geometry_schema = generate.load_schema_spec(
            "core/targeting.json#/properties/geo_proximity/items/properties/geometry",
        )
        targeting_geometry_generated = generate.schema_to_struct(
            "GeoProximityGeometry",
            targeting_geometry_schema,
        )
        self.assertIn("Type string `json:\"type\"`", targeting_geometry_generated)
        self.assertIn(
            "Coordinates []any `json:\"coordinates\"`",
            targeting_geometry_generated,
        )

        delivery_schema = generate.load_schema_spec(
            "governance/check-governance-request.json#/properties/delivery_metrics",
        )
        delivery_generated = generate.schema_to_struct(
            "GovernanceDeliveryMetrics",
            delivery_schema,
        )
        self.assertIn(
            "ReportingPeriod GovernanceDeliveryReportingPeriod `json:\"reporting_period\"`",
            delivery_generated,
        )
        self.assertIn("Spend *float64 `json:\"spend,omitempty\"`", delivery_generated)
        self.assertIn(
            "CumulativeSpend *float64 `json:\"cumulative_spend,omitempty\"`",
            delivery_generated,
        )
        self.assertIn(
            "Impressions *int `json:\"impressions,omitempty\"`",
            delivery_generated,
        )
        self.assertIn(
            "CumulativeImpressions *int `json:\"cumulative_impressions,omitempty\"`",
            delivery_generated,
        )
        self.assertIn(
            "GeoDistribution map[string]float64 `json:\"geo_distribution,omitempty\"`",
            delivery_generated,
        )
        self.assertIn(
            "ChannelDistribution map[string]float64 `json:\"channel_distribution,omitempty\"`",
            delivery_generated,
        )
        self.assertIn("Pacing string `json:\"pacing,omitempty\"`", delivery_generated)
        self.assertIn(
            "AudienceDistribution *GovernanceAudienceDistribution `json:\"audience_distribution,omitempty\"`",
            delivery_generated,
        )

        reporting_period_schema = generate.load_schema_spec(
            "governance/check-governance-request.json#/properties/delivery_metrics"
            "/properties/reporting_period",
        )
        reporting_period_generated = generate.schema_to_struct(
            "GovernanceDeliveryReportingPeriod",
            reporting_period_schema,
        )
        self.assertIn("Start string `json:\"start\"`", reporting_period_generated)
        self.assertIn("End string `json:\"end\"`", reporting_period_generated)

        audience_schema = generate.load_schema_spec(
            "governance/check-governance-request.json#/properties/delivery_metrics"
            "/properties/audience_distribution",
        )
        audience_generated = generate.schema_to_struct(
            "GovernanceAudienceDistribution",
            audience_schema,
        )
        self.assertIn("Baseline string `json:\"baseline\"`", audience_generated)
        self.assertIn(
            "BaselineDescription string `json:\"baseline_description,omitempty\"`",
            audience_generated,
        )
        self.assertIn("Indices map[string]float64 `json:\"indices\"`", audience_generated)
        self.assertIn(
            "CumulativeIndices map[string]float64 `json:\"cumulative_indices,omitempty\"`",
            audience_generated,
        )

        outcome_delivery_schema = generate.load_schema_spec(
            "governance/report-plan-outcome-request.json#/properties/delivery",
        )
        outcome_delivery_generated = generate.schema_to_struct(
            "ReportPlanOutcomeDelivery",
            outcome_delivery_schema,
        )
        self.assertIn(
            "ReportingPeriod *ReportPlanOutcomeDeliveryReportingPeriod `json:\"reporting_period\"`",
            outcome_delivery_generated,
        )
        self.assertIn(
            "Impressions *int `json:\"impressions,omitempty\"`",
            outcome_delivery_generated,
        )
        self.assertIn("CumulativeSpend float64 `json:\"cumulative_spend\"`", outcome_delivery_generated)
        self.assertIn("Currency string `json:\"currency\"`", outcome_delivery_generated)

        seller_response_schema = generate.load_schema_spec(
            "governance/report-plan-outcome-request.json#/properties/seller_response",
        )
        seller_response_generated = generate.schema_to_struct(
            "ReportPlanOutcomeSellerResponse",
            seller_response_schema,
        )
        self.assertIn(
            "CommittedBudget *float64 `json:\"committed_budget,omitempty\"`",
            seller_response_generated,
        )
        self.assertIn(
            "Packages []ReportPlanOutcomeSellerPackage `json:\"packages,omitempty\"`",
            seller_response_generated,
        )
        self.assertIn(
            "PlannedDelivery *PlannedDelivery `json:\"planned_delivery,omitempty\"`",
            seller_response_generated,
        )

        seller_package_schema = generate.load_schema_spec(
            "governance/report-plan-outcome-request.json#/properties/seller_response"
            "/properties/packages/items",
        )
        seller_package_generated = generate.schema_to_struct(
            "ReportPlanOutcomeSellerPackage",
            seller_package_schema,
        )
        self.assertIn("Budget *float64 `json:\"budget,omitempty\"`", seller_package_generated)

        outcome_reporting_period_schema = generate.load_schema_spec(
            "governance/report-plan-outcome-request.json#/properties/delivery"
            "/properties/reporting_period",
        )
        outcome_reporting_period_generated = generate.schema_to_struct(
            "ReportPlanOutcomeDeliveryReportingPeriod",
            outcome_reporting_period_schema,
        )
        self.assertIn("Start string `json:\"start\"`", outcome_reporting_period_generated)
        self.assertIn("End string `json:\"end\"`", outcome_reporting_period_generated)

        outcome_error_schema = generate.load_schema_spec(
            "governance/report-plan-outcome-request.json#/properties/error",
        )
        outcome_error_generated = generate.schema_to_struct(
            "ReportPlanOutcomeError",
            outcome_error_schema,
        )
        self.assertIn("Code string `json:\"code,omitempty\"`", outcome_error_generated)
        self.assertIn("Message string `json:\"message,omitempty\"`", outcome_error_generated)

        outcome_plan_summary_schema = generate.load_schema_spec(
            "governance/report-plan-outcome-response.json#/properties/plan_summary",
        )
        outcome_plan_summary_generated = generate.schema_to_struct(
            "ReportPlanOutcomePlanSummary",
            outcome_plan_summary_schema,
        )
        self.assertIn(
            "TotalCommitted *float64 `json:\"total_committed,omitempty\"`",
            outcome_plan_summary_generated,
        )
        self.assertIn(
            "BudgetRemaining *float64 `json:\"budget_remaining,omitempty\"`",
            outcome_plan_summary_generated,
        )

        policy_exemplars_schema = generate.load_schema_spec(
            "governance/policy-entry.json#/properties/exemplars",
        )
        policy_exemplars_generated = generate.schema_to_struct(
            "PolicyExemplars",
            policy_exemplars_schema,
        )
        self.assertIn(
            "Pass []PolicyExemplar `json:\"pass,omitempty\"`",
            policy_exemplars_generated,
        )
        self.assertIn(
            "Fail []PolicyExemplar `json:\"fail,omitempty\"`",
            policy_exemplars_generated,
        )

        policy_exemplar_schema = generate.load_schema_spec(
            "governance/policy-entry.json#/$defs/exemplar",
        )
        policy_exemplar_generated = generate.schema_to_struct(
            "PolicyExemplar",
            policy_exemplar_schema,
        )
        self.assertIn("Scenario string `json:\"scenario\"`", policy_exemplar_generated)
        self.assertIn("Explanation string `json:\"explanation\"`", policy_exemplar_generated)

        incomplete_schema = generate.load_schema_spec(
            "media-buy/get-products-response.json#/properties/incomplete/items",
        )
        incomplete_generated = generate.schema_to_struct(
            "GetProductsIncompleteItem",
            incomplete_schema,
        )
        self.assertIn("Scope string `json:\"scope\"`", incomplete_generated)
        self.assertIn("Description string `json:\"description\"`", incomplete_generated)
        self.assertIn(
            "EstimatedWait *Duration `json:\"estimated_wait,omitempty\"`",
            incomplete_generated,
        )

        sync_plan_schema = generate.load_schema_spec(
            "governance/sync-plans-response.json#/properties/plans/items",
        )
        sync_plan_generated = generate.schema_to_struct(
            "SyncPlansPlan",
            sync_plan_schema,
        )
        self.assertIn("PlanID string `json:\"plan_id\"`", sync_plan_generated)
        self.assertIn("Status string `json:\"status\"`", sync_plan_generated)
        self.assertIn("Version int `json:\"version\"`", sync_plan_generated)
        self.assertIn(
            "Categories []SyncPlansPlanCategory `json:\"categories,omitempty\"`",
            sync_plan_generated,
        )
        self.assertIn(
            "ResolvedPolicies []SyncPlansResolvedPolicy `json:\"resolved_policies,omitempty\"`",
            sync_plan_generated,
        )

        sync_plan_category_schema = generate.load_schema_spec(
            "governance/sync-plans-response.json#/properties/plans/items"
            "/properties/categories/items",
        )
        sync_plan_category_generated = generate.schema_to_struct(
            "SyncPlansPlanCategory",
            sync_plan_category_schema,
        )
        self.assertIn(
            "CategoryID string `json:\"category_id\"`",
            sync_plan_category_generated,
        )
        self.assertIn("Status string `json:\"status\"`", sync_plan_category_generated)

        sync_plan_policy_schema = generate.load_schema_spec(
            "governance/sync-plans-response.json#/properties/plans/items"
            "/properties/resolved_policies/items",
        )
        sync_plan_policy_generated = generate.schema_to_struct(
            "SyncPlansResolvedPolicy",
            sync_plan_policy_schema,
        )
        self.assertIn("PolicyID string `json:\"policy_id\"`", sync_plan_policy_generated)
        self.assertIn("Source string `json:\"source\"`", sync_plan_policy_generated)
        self.assertIn(
            "Enforcement PolicyEnforcement `json:\"enforcement\"`",
            sync_plan_policy_generated,
        )
        self.assertIn("Reason string `json:\"reason,omitempty\"`", sync_plan_policy_generated)

        check_finding_schema = generate.load_schema_spec(
            "governance/check-governance-response.json#/properties/findings/items",
        )
        check_finding_generated = generate.schema_to_struct(
            "CheckGovernanceFinding",
            check_finding_schema,
        )
        self.assertIn("CategoryID string `json:\"category_id\"`", check_finding_generated)
        self.assertIn("PolicyID string `json:\"policy_id,omitempty\"`", check_finding_generated)
        self.assertIn("SourcePlanID string `json:\"source_plan_id,omitempty\"`", check_finding_generated)
        self.assertIn(
            "Severity EscalationSeverity `json:\"severity\"`",
            check_finding_generated,
        )
        self.assertIn("Explanation string `json:\"explanation\"`", check_finding_generated)
        self.assertIn("Details map[string]any `json:\"details,omitempty\"`", check_finding_generated)
        self.assertIn("Confidence *float64 `json:\"confidence,omitempty\"`", check_finding_generated)
        self.assertIn(
            "UncertaintyReason string `json:\"uncertainty_reason,omitempty\"`",
            check_finding_generated,
        )

        outcome_finding_schema = generate.load_schema_spec(
            "governance/report-plan-outcome-response.json#/properties/findings/items",
        )
        outcome_finding_generated = generate.schema_to_struct(
            "ReportPlanOutcomeFinding",
            outcome_finding_schema,
        )
        self.assertIn("CategoryID string `json:\"category_id\"`", outcome_finding_generated)
        self.assertIn(
            "Severity EscalationSeverity `json:\"severity\"`",
            outcome_finding_generated,
        )
        self.assertIn("Explanation string `json:\"explanation\"`", outcome_finding_generated)
        self.assertIn("Details map[string]any `json:\"details,omitempty\"`", outcome_finding_generated)

        plan_audit_schema = generate.load_schema_spec(
            "governance/get-plan-audit-logs-response.json#/properties/plans/items",
        )
        plan_audit_generated = generate.schema_to_struct(
            "PlanAuditLog",
            plan_audit_schema,
        )
        self.assertIn("PlanID string `json:\"plan_id\"`", plan_audit_generated)
        self.assertIn("PlanVersion int `json:\"plan_version\"`", plan_audit_generated)
        self.assertIn("Budget PlanAuditBudget `json:\"budget\"`", plan_audit_generated)
        self.assertIn(
            "ChannelAllocation map[string]PlanAuditChannelAllocation `json:\"channel_allocation,omitempty\"`",
            plan_audit_generated,
        )
        self.assertIn("Summary PlanAuditSummary `json:\"summary\"`", plan_audit_generated)
        self.assertIn(
            "Entries []PlanAuditEntry `json:\"entries,omitempty\"`",
            plan_audit_generated,
        )
        self.assertIn(
            "GovernedActions []PlanAuditGovernedAction `json:\"governed_actions\"`",
            plan_audit_generated,
        )

        plan_audit_budget_schema = generate.load_schema_spec(
            "governance/get-plan-audit-logs-response.json#/properties/plans/items"
            "/properties/budget",
        )
        plan_audit_budget_generated = generate.schema_to_struct(
            "PlanAuditBudget",
            plan_audit_budget_schema,
        )
        self.assertIn("Authorized *float64 `json:\"authorized,omitempty\"`", plan_audit_budget_generated)
        self.assertIn("Committed *float64 `json:\"committed,omitempty\"`", plan_audit_budget_generated)

        plan_audit_summary_schema = generate.load_schema_spec(
            "governance/get-plan-audit-logs-response.json#/properties/plans/items"
            "/properties/summary",
        )
        plan_audit_summary_generated = generate.schema_to_struct(
            "PlanAuditSummary",
            plan_audit_summary_schema,
        )
        self.assertIn("ChecksPerformed *int `json:\"checks_performed,omitempty\"`", plan_audit_summary_generated)
        self.assertIn("Statuses *PlanAuditStatusCounts `json:\"statuses,omitempty\"`", plan_audit_summary_generated)
        self.assertIn("Escalations []PlanAuditEscalation `json:\"escalations,omitempty\"`", plan_audit_summary_generated)
        self.assertIn("DriftMetrics *PlanAuditDriftMetrics `json:\"drift_metrics,omitempty\"`", plan_audit_summary_generated)

        plan_audit_entry_schema = generate.load_schema_spec(
            "governance/get-plan-audit-logs-response.json#/properties/plans/items"
            "/properties/entries/items",
        )
        plan_audit_entry_generated = generate.schema_to_struct(
            "PlanAuditEntry",
            plan_audit_entry_schema,
        )
        self.assertIn("Verdict *GovernanceDecision `json:\"verdict,omitempty\"`", plan_audit_entry_generated)
        self.assertIn("Mode *GovernanceMode `json:\"mode,omitempty\"`", plan_audit_entry_generated)
        self.assertIn("Findings []PlanAuditFinding `json:\"findings,omitempty\"`", plan_audit_entry_generated)
        self.assertIn("Outcome *OutcomeType `json:\"outcome,omitempty\"`", plan_audit_entry_generated)
        self.assertIn("CommittedBudget *float64 `json:\"committed_budget,omitempty\"`", plan_audit_entry_generated)
        self.assertIn("PurchaseType *PurchaseType `json:\"purchase_type,omitempty\"`", plan_audit_entry_generated)

        plan_audit_finding_schema = generate.load_schema_spec(
            "governance/get-plan-audit-logs-response.json#/properties/plans/items"
            "/properties/entries/items/properties/findings/items",
        )
        plan_audit_finding_generated = generate.schema_to_struct(
            "PlanAuditFinding",
            plan_audit_finding_schema,
        )
        self.assertIn("Severity EscalationSeverity `json:\"severity\"`", plan_audit_finding_generated)
        self.assertIn("Confidence *float64 `json:\"confidence,omitempty\"`", plan_audit_finding_generated)

        sync_governance_success_schema = generate.load_schema_spec(
            "account/sync-governance-response.json#/oneOf/0",
        )
        sync_governance_accounts_type, reason = generate.field_go_type_info(
            "SyncGovernanceSuccess",
            "accounts",
            generate.schema_properties(sync_governance_success_schema)["accounts"],
            generate.schema_required_names(sync_governance_success_schema),
        )
        self.assertEqual("[]SyncGovernanceAccountResult", sync_governance_accounts_type)
        self.assertIsNone(reason)

        sync_governance_account_schema = generate.load_schema_spec(
            "account/sync-governance-response.json#/oneOf/0/properties/accounts/items",
        )
        sync_governance_account_generated = generate.schema_to_struct(
            "SyncGovernanceAccountResult",
            sync_governance_account_schema,
        )
        self.assertIn(
            "Account AccountReference `json:\"account\"`",
            sync_governance_account_generated,
        )
        self.assertIn(
            "GovernanceAgents []SyncGovernanceAgentResult `json:\"governance_agents,omitempty\"`",
            sync_governance_account_generated,
        )
        self.assertIn(
            "Errors []AdcpError `json:\"errors,omitempty\"`",
            sync_governance_account_generated,
        )

        preview_batch_request_schema = generate.load_schema_spec(
            "creative/preview-creative-request.json#/properties/requests/items",
        )
        preview_batch_request_generated = generate.schema_to_struct(
            "PreviewCreativeBatchRequest",
            preview_batch_request_schema,
        )
        self.assertIn(
            "CreativeManifest *CreativeManifest `json:\"creative_manifest,omitempty\"`",
            preview_batch_request_generated,
        )
        self.assertIn(
            "Inputs []PreviewCreativeInput `json:\"inputs,omitempty\"`",
            preview_batch_request_generated,
        )

        forced_directive_schema = generate.load_schema_spec(
            "compliance/comply-test-controller-response.json#/oneOf/3/properties/forced",
        )
        forced_directive_generated = generate.schema_to_struct(
            "ForcedDirective",
            forced_directive_schema,
        )
        self.assertIn("Arm string `json:\"arm\"`", forced_directive_generated)
        self.assertIn("TaskID string `json:\"task_id,omitempty\"`", forced_directive_generated)

        plan_audit_action_schema = generate.load_schema_spec(
            "governance/get-plan-audit-logs-response.json#/properties/plans/items"
            "/properties/governed_actions/items",
        )
        plan_audit_action_generated = generate.schema_to_struct(
            "PlanAuditGovernedAction",
            plan_audit_action_schema,
        )
        self.assertIn("PurchaseType PurchaseType `json:\"purchase_type\"`", plan_audit_action_generated)
        self.assertIn("Committed float64 `json:\"committed\"`", plan_audit_action_generated)

    def test_typed_inline_objects_leave_unreviewed_any_coverage(self):
        records = [
            (record["type"], record["json"])
            for record in generate.any_coverage_report()["records"]
            if not record["allowed"]
        ]
        self.assertEqual([], records)

        self.assertNotIn(("ListCreativesRequest", "sort"), records)
        self.assertNotIn(("ArtifactWebhookPayload", "pagination"), records)
        self.assertNotIn(("ArtifactWebhookPayload", "artifacts"), records)
        self.assertNotIn(("ComplyTestControllerRequest", "params"), records)
        self.assertNotIn(("PerformanceFeedback", "measurement_period"), records)
        self.assertNotIn(("PlannedDelivery", "geo"), records)
        self.assertNotIn(("Account", "setup"), records)
        self.assertNotIn(("CreativeBrief", "messaging"), records)
        self.assertNotIn(("CreativeBrief", "compliance"), records)
        self.assertNotIn(("EventCustomData", "contents"), records)
        self.assertNotIn(("PolicyCategoryDefinition", "regulatory_frameworks"), records)
        self.assertNotIn(("CreativeFormat", "supported_macros"), records)
        self.assertNotIn(("UserMatch", "uids"), records)
        self.assertNotIn(("GetProductsRequest", "filters"), records)
        self.assertNotIn(("ProductFilters", "required_features"), records)
        self.assertNotIn(("ProductFilters", "signal_targeting"), records)
        self.assertNotIn(("Targeting", "geo_proximity"), records)
        self.assertNotIn(("SyncGovernanceSuccess", "accounts"), records)
        self.assertNotIn(("PreviewCreativeRequest", "inputs"), records)
        self.assertNotIn(("PreviewCreativeRequest", "requests"), records)
        self.assertNotIn(("ForcedDirectiveSuccess", "forced"), records)
        self.assertNotIn(("CheckGovernanceRequest", "delivery_metrics"), records)
        self.assertNotIn(("ReportPlanOutcomeRequest", "seller_response"), records)
        self.assertNotIn(("ReportPlanOutcomeRequest", "delivery"), records)
        self.assertNotIn(("ReportPlanOutcomeRequest", "error"), records)
        self.assertNotIn(("ReportPlanOutcomeResponse", "plan_summary"), records)
        self.assertNotIn(("PolicyEntry", "exemplars"), records)
        self.assertNotIn(("GetProductsResponse", "incomplete"), records)
        self.assertNotIn(("SyncPlansResponse", "plans"), records)
        self.assertNotIn(("CheckGovernanceResponse", "findings"), records)
        self.assertNotIn(("ReportPlanOutcomeResponse", "findings"), records)
        self.assertNotIn(("CheckGovernanceResponse", "conditions"), records)
        self.assertNotIn(("GetPlanAuditLogsResponse", "plans"), records)
        self.assertNotIn(("GetSignalsResponse", "signals"), records)
        self.assertNotIn(("GetSignalsResponseSignal", "coverage_forecast"), records)
        self.assertNotIn(("SignalCoverageForecast", "scope"), records)

        get_signals = generate.load_schema("signals/get-signals-response.json")
        go_type, reason = generate.field_go_type_info(
            "GetSignalsResponse",
            "signals",
            get_signals["properties"]["signals"],
            set(),
        )
        self.assertEqual("[]GetSignalsResponseSignal", go_type)
        self.assertIsNone(reason)

        signal_item = generate.load_schema_spec(
            "signals/get-signals-response.json#/properties/signals/items",
        )
        generated_signal = generate.schema_to_struct(
            "GetSignalsResponseSignal",
            signal_item,
        )
        self.assertIn(
            "// GetSignalsResponseSignal — GetSignals response row with listing identity",
            generated_signal,
        )
        self.assertIn(
            "SegmentationCriteria string `json:\"segmentation_criteria,omitempty\"` // Rules governing inclusion",
            generated_signal,
        )
        allowed = [
            (record["type"], record["json"], record["allowance"])
            for record in generate.any_coverage_report()["records"]
            if record["allowed"]
        ]
        self.assertIn(
            (
                "ProductFilterGeometry",
                "coordinates",
                "GeoJSON coordinates are shape-dependent for Polygon/MultiPolygon",
            ),
            allowed,
        )

        self.assertIn(
            (
                "CheckGovernanceFinding",
                "details",
                "governance finding details are structured but category-specific",
            ),
            allowed,
        )
        self.assertIn(
            (
                "ReportPlanOutcomeFinding",
                "details",
                "outcome finding details are structured but category-specific",
            ),
            allowed,
        )
        self.assertIn(
            (
                "GeoProximityGeometry",
                "coordinates",
                "GeoJSON coordinates are shape-dependent for Polygon/MultiPolygon",
            ),
            allowed,
        )
        self.assertIn(
            (
                "CatalogFieldMapping",
                "value",
                "catalog static literal values can be strings, numbers, booleans, arrays, or objects",
            ),
            allowed,
        )
        self.assertIn(
            (
                "CatalogFieldMapping",
                "default",
                "catalog fallback literal values can be strings, numbers, booleans, arrays, or objects",
            ),
            allowed,
        )
        self.assertIn(
            (
                "MCPWebhookPayload",
                "result",
                "core/async-response-data.json is a task-specific response union",
            ),
            allowed,
        )
        self.assertIn(
            (
                "Artifact",
                "assets",
                "artifact assets are a discriminated content union",
            ),
            allowed,
        )
        self.assertIn(
            (
                "ComplyTestControllerRequest",
                "params",
                "compliance controller params are scenario-specific and must preserve explicit scalar values",
            ),
            allowed,
        )

    def test_field_description_fallback_specs_resolve(self):
        for (type_name, json_name), spec in generate.FIELD_DESCRIPTION_FALLBACK_SPECS.items():
            with self.subTest(type_name=type_name, json_name=json_name):
                self.assertNotIn((type_name, json_name), generate.FIELD_DESCRIPTION_OVERRIDES)
                fallback = generate.load_schema_spec(spec)
                self.assertIsInstance(fallback, dict)
                self.assertTrue(fallback.get("description"))
                self.assertTrue(generate.field_description(type_name, json_name, {}))


class SchemaFixtureCase(unittest.TestCase):
    """Installs in-memory schemas in place of the downloaded bundle."""

    def setUp(self):
        self.original_core_schemas = generate.CORE_SCHEMAS
        self.original_support_schemas = generate.SUPPORT_SCHEMAS
        self.original_tool_schemas = generate.TOOL_SCHEMAS
        self.original_webhook_schemas = generate.WEBHOOK_SCHEMAS
        self.original_inline_schema_types = generate.INLINE_SCHEMA_TYPES
        self.original_union_schema_types = generate.UNION_SCHEMA_TYPES
        self.original_known_types = generate.KNOWN_TYPES
        self.original_load_schema = generate.load_schema
        self.original_schema_exists = generate.schema_exists
        self.original_ref_to_schema_path = generate.ref_to_schema_path
        generate._reset_will_generate_cache()

    def tearDown(self):
        generate.CORE_SCHEMAS = self.original_core_schemas
        generate.SUPPORT_SCHEMAS = self.original_support_schemas
        generate.TOOL_SCHEMAS = self.original_tool_schemas
        generate.WEBHOOK_SCHEMAS = self.original_webhook_schemas
        generate.INLINE_SCHEMA_TYPES = self.original_inline_schema_types
        generate.UNION_SCHEMA_TYPES = self.original_union_schema_types
        generate.KNOWN_TYPES = self.original_known_types
        generate.load_schema = self.original_load_schema
        generate.schema_exists = self.original_schema_exists
        generate.ref_to_schema_path = self.original_ref_to_schema_path
        generate._reset_will_generate_cache()

    def install_schema_fixture(self, schemas, core=None, tool=None):
        generate.CORE_SCHEMAS = list(core or [])
        generate.SUPPORT_SCHEMAS = []
        generate.TOOL_SCHEMAS = list(tool or [])
        generate.WEBHOOK_SCHEMAS = []
        generate.INLINE_SCHEMA_TYPES = OrderedDict()
        generate.UNION_SCHEMA_TYPES = OrderedDict()
        generate.KNOWN_TYPES = set()

        def schema_exists(path):
            return path in schemas

        def load_schema(path):
            return schemas[path]

        def ref_to_schema_path(ref):
            prefix = "/schemas/test/"
            if not isinstance(ref, str) or not ref.startswith(prefix):
                return None
            path = ref[len(prefix):].split("#", 1)[0]
            return path if path in schemas else None

        generate.schema_exists = schema_exists
        generate.load_schema = load_schema
        generate.ref_to_schema_path = ref_to_schema_path
        generate._reset_will_generate_cache()


class AutoRefDiscoveryTest(SchemaFixtureCase):
    def test_auto_ref_discovery_exports_only_clean_reachable_object_types(self):
        paths = set(generate.auto_ref_schema_paths())

        self.assertIn("core/creative-variable.json", paths)
        self.assertIn("core/macro-resolution-capability.json", paths)
        self.assertNotIn("content-standards/artifact.json", paths)
        self.assertNotIn("core/overlay.json", paths)

        unreviewed_auto_ref = [
            (record["type"], record["json"], record["reason"])
            for record in generate.any_coverage_report()["records"]
            if record["section"] == "auto_ref" and not record["allowed"]
        ]
        self.assertEqual([], unreviewed_auto_ref)

    def test_discriminated_oneof_object_refs_are_auto_generatable(self):
        schema = {
            "discriminator": {"propertyName": "scope"},
            "oneOf": [
                {
                    "type": "object",
                    "properties": {
                        "scope": {"const": "product"},
                        "signal_id": {"type": "string"},
                    },
                },
                {
                    "type": "object",
                    "properties": {
                        "scope": {"const": "data_provider"},
                        "data_provider_domain": {"type": "string"},
                    },
                },
            ],
        }

        self.assertTrue(generate.can_auto_generate_ref_schema(schema))

    def test_local_string_schema_refs_resolve_to_string(self):
        go_type, reason = generate.resolve_go_type_info({
            "$ref": "/schemas/test/core/x-entity-types.json",
        })

        self.assertEqual("string", go_type)
        self.assertIsNone(reason)

    def test_validation_only_allof_resolves_to_ref_type(self):
        go_type, reason = generate.resolve_go_type_info({
            "allOf": [
                {"$ref": "/schemas/test/core/publisher-property-selector.json"},
                {"not": {"required": ["publisher_domains"]}},
            ],
        })

        self.assertEqual("PublisherPropertySelector", go_type)
        self.assertIsNone(reason)

    def test_required_only_allof_branch_resolves_to_ref_type(self):
        go_type, reason = generate.resolve_go_type_info({
            "allOf": [
                {"$ref": "/schemas/test/core/account.json"},
                {
                    "type": "object",
                    "required": ["brand"],
                },
            ],
        })

        self.assertEqual("Account", go_type)
        self.assertIsNone(reason)

    def test_structural_allof_without_named_inline_type_stays_unreviewed(self):
        go_type, reason = generate.resolve_go_type_info({
            "allOf": [
                {"$ref": "/schemas/test/core/account.json"},
                {
                    "type": "object",
                    "properties": {
                        "authorization": {"type": "string"},
                    },
                },
            ],
        })

        self.assertEqual("any", go_type)
        self.assertEqual("unsupported_allOf", reason)

    def test_auto_ref_discovery_traverses_unemitted_wrapper_schemas(self):
        self.install_schema_fixture(
            {
                "root.json": {
                    "type": "object",
                    "properties": {
                        "wrapper": {"$ref": "/schemas/test/wrapper.json"},
                    },
                },
                "wrapper.json": {
                    "type": "object",
                    "properties": {
                        "leaf": {"$ref": "/schemas/test/leaf.json"},
                        "open": {
                            "type": "object",
                            "properties": {
                                "nested": {"type": "string"},
                            },
                        },
                    },
                },
                "leaf.json": {
                    "type": "object",
                    "properties": {
                        "leaf_id": {"type": "string"},
                    },
                },
            },
            core=["root.json"],
        )

        self.assertEqual(("leaf.json",), generate.auto_ref_schema_paths())

    def test_auto_ref_filter_is_fixed_point_for_dropped_peer_refs(self):
        self.install_schema_fixture(
            {
                "root.json": {
                    "type": "object",
                    "properties": {
                        "a": {"$ref": "/schemas/test/a.json"},
                    },
                },
                "a.json": {
                    "type": "object",
                    "properties": {
                        "b": {"$ref": "/schemas/test/b.json"},
                    },
                },
                "b.json": {
                    "type": "object",
                    "properties": {
                        "open": {
                            "type": "object",
                            "properties": {
                                "nested": {"type": "string"},
                            },
                        },
                    },
                },
            },
            core=["root.json"],
        )

        self.assertEqual((), generate.auto_ref_schema_paths())

    def test_auto_ref_discovery_fails_on_name_collision(self):
        self.install_schema_fixture(
            {
                "root.json": {
                    "type": "object",
                    "properties": {
                        "a": {"$ref": "/schemas/test/alpha/shared.json"},
                        "b": {"$ref": "/schemas/test/beta/shared.json"},
                    },
                },
                "alpha/shared.json": {
                    "type": "object",
                    "properties": {"a": {"type": "string"}},
                },
                "beta/shared.json": {
                    "type": "object",
                    "properties": {"b": {"type": "string"}},
                },
            },
            core=["root.json"],
        )

        with self.assertRaisesRegex(ValueError, "auto-discovered schema type name collision"):
            generate.auto_ref_schema_paths()

    def test_tool_allof_schema_is_generated_and_covered(self):
        self.install_schema_fixture(
            {
                "tool.json": {
                    "allOf": [
                        {
                            "type": "object",
                            "properties": {"id": {"type": "string"}},
                            "required": ["id"],
                        },
                        {
                            "type": "object",
                            "properties": {"name": {"type": "string"}},
                        },
                    ],
                },
            },
            tool=["tool.json"],
        )

        entries = list(generate.generated_schema_entries())

        self.assertEqual(1, len(entries))
        self.assertEqual("Tool", entries[0]["name"])
        self.assertEqual("struct", entries[0]["kind"])
        generated = generate.schema_to_struct("Tool", entries[0]["schema_obj"])
        self.assertIn("ID string `json:\"id\"`", generated)
        self.assertIn("Name string `json:\"name,omitempty\"`", generated)


def commitment_union_schema(extra_properties=None):
    """A discriminated tool-response union with spaced branch titles."""
    done = {
        "title": "Work Done",
        "type": "object",
        "properties": {
            "status": {"type": "string", "const": "completed"},
            "item_id": {"type": "string"},
            "count": {"type": "integer"},
            "replayed": {"type": "boolean", "const": True},
        },
        "required": ["status", "item_id", "count"],
    }
    done["properties"].update(extra_properties or {})
    return {
        "type": "object",
        "discriminator": {"propertyName": "status"},
        "oneOf": [
            done,
            {
                "title": "Work Failed",
                "type": "object",
                "properties": {
                    "status": {"type": "string", "const": "failed"},
                    "errors": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["status", "errors"],
            },
        ],
    }


class ComposedUnionGenerationTest(SchemaFixtureCase):
    def test_variant_names_follow_branch_titles(self):
        self.assertEqual("CreateMediaBuySuccess", generate.union_variant_go_name("CreateMediaBuySuccess"))
        self.assertEqual("CommittedMediaBuy", generate.union_variant_go_name("Committed Media Buy"))
        self.assertEqual("ControlApplied", generate.union_variant_go_name("Control applied"))
        self.assertEqual("MediaBuyID", generate.union_variant_go_name("Media Buy ID"))
        self.assertEqual("", generate.union_variant_go_name(""))
        with self.assertRaisesRegex(ValueError, "cannot be converted to a Go type name"):
            generate.union_variant_go_name("!!!")
        with self.assertRaisesRegex(ValueError, "cannot be converted to a Go type name"):
            generate.union_variant_go_name("2 Fast")

    def test_union_is_found_through_allof_and_ref(self):
        union = commitment_union_schema()
        self.install_schema_fixture({
            "union.json": union,
            "via-ref.json": {"$ref": "/schemas/test/union.json"},
            "via-allof.json": {"allOf": [{"$ref": "/schemas/test/union.json"}]},
            "via-chain.json": {"allOf": [{"$ref": "/schemas/test/via-allof.json"}]},
            "via-validation.json": {
                "allOf": [
                    {"$ref": "/schemas/test/union.json"},
                    {"not": {"required": ["errors"]}},
                    {"if": {"required": ["a"]}, "then": {"required": ["b"]}},
                ],
            },
        })

        for path in ("via-ref.json", "via-allof.json", "via-chain.json", "via-validation.json"):
            with self.subTest(path=path):
                found = generate.resolve_composed_union(generate.load_schema(path))
                self.assertEqual("union.json", found[0])
                self.assertIs(union, found[1])

    def test_only_a_pure_pass_through_counts_as_a_composed_union(self):
        self.install_schema_fixture({
            "union.json": commitment_union_schema(),
            "plain.json": {"type": "object", "properties": {"id": {"type": "string"}}},
            "adds-field.json": {
                "allOf": [
                    {"$ref": "/schemas/test/union.json"},
                    {"properties": {"extra": {"type": "string"}}},
                ],
            },
            "adds-object.json": {
                "allOf": [
                    {"$ref": "/schemas/test/union.json"},
                    {"$ref": "/schemas/test/plain.json"},
                ],
            },
            "two-unions.json": {
                "allOf": [
                    {"$ref": "/schemas/test/union.json"},
                    {"$ref": "/schemas/test/union.json"},
                ],
            },
            "fragment.json": {"$ref": "/schemas/test/union.json#/oneOf/0"},
            "own-properties.json": {
                "properties": {"id": {"type": "string"}},
                "allOf": [{"$ref": "/schemas/test/union.json"}],
            },
            "ref-to-plain.json": {"allOf": [{"$ref": "/schemas/test/plain.json"}]},
        })

        for path in (
            "union.json",  # a top-level oneOf is handled directly, not "through"
            "plain.json",
            "adds-field.json",
            "adds-object.json",
            "two-unions.json",
            "fragment.json",
            "own-properties.json",
            "ref-to-plain.json",
        ):
            with self.subTest(path=path):
                self.assertIsNone(generate.resolve_composed_union(generate.load_schema(path)))

    def install_two_tools_over_one_union(self, union=None):
        self.install_schema_fixture(
            {
                "union-result.json": union or commitment_union_schema(),
                "first-response.json": {
                    "description": "First tool.",
                    "allOf": [{"$ref": "/schemas/test/union-result.json"}],
                },
                "second-response.json": {
                    "allOf": [{"$ref": "/schemas/test/union-result.json"}],
                },
            },
            tool=["first-response.json", "second-response.json"],
        )

    def test_tool_responses_share_one_union_and_alias_it(self):
        self.install_two_tools_over_one_union()

        entries = list(generate.generated_schema_entries())

        self.assertEqual(
            [
                ("union_interface", "UnionResult"),
                ("struct", "WorkDone"),
                ("struct", "WorkFailed"),
                ("union_alias", "FirstResponse"),
                ("union_alias", "SecondResponse"),
            ],
            [(entry["kind"], entry["name"]) for entry in entries],
        )
        self.assertEqual({"UnionResult"}, {e["union"] for e in entries if e["kind"] == "union_alias"})
        self.assertEqual("union-result.json#/oneOf/1", entries[2]["schema"])
        alias_src = generate.composed_union_alias_to_type(
            "FirstResponse", "UnionResult", entries[3]["schema_obj"],
        )
        self.assertIn("// FirstResponse — First tool.", alias_src)
        self.assertIn("type FirstResponse = UnionResult", alias_src)
        self.assertIn("type SecondResponse = UnionResult", generate.composed_union_alias_to_type(
            "SecondResponse", "UnionResult", entries[4]["schema_obj"],
        ))

    def test_composed_union_names_are_generated_and_not_auto_exported_as_a_struct(self):
        self.install_two_tools_over_one_union()

        names = generate._will_generate_set()
        self.assertTrue({"FirstResponse", "SecondResponse", "UnionResult"} <= names)
        self.assertEqual({"union-result.json"}, generate.composed_union_target_paths())
        # The union file is a oneOf with a discriminator, which auto-discovery
        # would otherwise flatten into one struct named UnionResult.
        self.assertEqual((), generate.auto_ref_schema_paths())

    def test_composed_union_variants_may_not_reuse_a_generated_name(self):
        self.install_two_tools_over_one_union()
        generate.KNOWN_TYPES = {"WorkDone"}
        generate._reset_will_generate_cache()

        with self.assertRaisesRegex(ValueError, "variant WorkDone .* collides"):
            list(generate.generated_schema_entries())

    def test_composed_union_discovers_the_types_its_variants_reference(self):
        union = commitment_union_schema({"item": {"$ref": "/schemas/test/item.json"}})
        self.install_schema_fixture(
            {
                "union-result.json": union,
                "item.json": {"type": "object", "properties": {"sku": {"type": "string"}}},
                "tool-response.json": {"allOf": [{"$ref": "/schemas/test/union-result.json"}]},
            },
            tool=["tool-response.json"],
        )

        self.assertEqual(("item.json",), generate.auto_ref_schema_paths())

    def test_variant_refs_stay_undiscovered_for_a_top_level_response_union(self):
        # Pins what this change leaves alone: a tool response that is itself a
        # oneOf keeps its variants' references out of auto-discovery.
        union = commitment_union_schema({"item": {"$ref": "/schemas/test/item.json"}})
        self.install_schema_fixture(
            {
                "item.json": {"type": "object", "properties": {"sku": {"type": "string"}}},
                "tool-response.json": union,
            },
            tool=["tool-response.json"],
        )

        self.assertEqual((), generate.auto_ref_schema_paths())

    def test_branch_that_only_narrows_a_shared_field_keeps_its_type(self):
        self.install_schema_fixture({
            "base.json": {
                "type": "object",
                "properties": {
                    "task": {"type": "string", "enum": ["a", "b"]},
                    "action": {"type": "string"},
                    "mode": {"type": "string"},
                },
                "required": ["task", "action"],
                "additionalProperties": False,
            },
        })
        with mock.patch.object(generate, "resolve_ref_schema", side_effect=lambda ref: generate.load_schema("base.json")):
            union = {
                "oneOf": [
                    {
                        "allOf": [{"$ref": "/schemas/test/base.json"}],
                        "required": ["task"],
                        "properties": {"task": {"const": "a"}, "action": {"enum": ["x", "y"]}},
                    },
                    {
                        "allOf": [{"$ref": "/schemas/test/base.json"}],
                        "required": ["task"],
                        "properties": {"task": {"const": "b"}, "action": {"enum": ["z"]}},
                    },
                ],
            }

            props = generate.schema_properties(union)
            required = generate.schema_required_names(union)
            source = generate.schema_to_struct("Shared", union)

        self.assertEqual({"type": "string"}, dict(props["action"]))
        self.assertEqual({"task", "action"}, required)
        self.assertIn('Task string `json:"task"`', source)
        self.assertIn('Action string `json:"action"`', source)
        self.assertIn('Mode string `json:"mode,omitempty"`', source)
        self.assertNotIn("any", source)

    def test_boolean_schema_in_a_later_branch_does_not_drop_the_field(self):
        # format-option-ref.json forbids publisher_domain in its product-scoped
        # branch with `false`; the publisher-scoped branch still declares it.
        union = {
            "oneOf": [
                {"properties": {"scope": {"const": "publisher"}, "domain": {"type": "string"}}},
                {"properties": {"scope": {"const": "product"}, "domain": False}},
            ],
        }
        self.assertEqual({"type": "string"}, dict(generate.schema_properties(union)["domain"]))
        self.assertIn('Domain string `json:"domain,omitempty"`', generate.schema_to_struct("Ref", union))

        # A real declaration after a `false` still wins.
        reversed_union = {"oneOf": [union["oneOf"][1], union["oneOf"][0]]}
        self.assertEqual({"type": "string"}, dict(generate.schema_properties(reversed_union)["domain"]))

    @unittest.skipUnless(
        (generate.SCRIPT_DIR / "core" / "format-option-ref.json").exists(),
        "schema bundle has not been downloaded",
    )
    def test_format_option_ref_keeps_the_publisher_domain(self):
        source = generate.schema_to_struct(
            "FormatOptionRef", generate.load_schema("core/format-option-ref.json"),
        )
        self.assertIn('PublisherDomain string `json:"publisher_domain,omitempty"`', source)

    def test_shared_base_requirements_apply_only_when_every_branch_extends_it(self):
        base = {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}
        with mock.patch.object(generate, "resolve_ref_schema", return_value=base):
            every_branch = {
                "oneOf": [
                    {"allOf": [{"$ref": "/schemas/test/base.json"}]},
                    {"allOf": [{"$ref": "/schemas/test/base.json"}], "properties": {"a": {"type": "string"}}},
                ],
            }
            one_branch = {
                "oneOf": [
                    {"allOf": [{"$ref": "/schemas/test/base.json"}]},
                    {"properties": {"a": {"type": "string"}}},
                ],
            }
            no_base = {"oneOf": [{"required": ["id"]}, {"required": ["id"]}]}

            self.assertEqual({"id"}, generate.schema_required_names(every_branch))
            self.assertEqual(set(), generate.schema_required_names(one_branch))
            # Existing behaviour, unchanged: branch requirements are not merged.
            self.assertEqual(set(), generate.schema_required_names(no_base))

    @unittest.skipUnless(shutil.which("go"), "go command not found")
    def test_composed_union_runtime_accepts_variants_through_both_aliases(self):
        union = commitment_union_schema()
        self.install_two_tools_over_one_union(union)
        generated = "\n".join([
            generate.union_interface_to_type("UnionResult", union, "union-result.json"),
            *(
                generate.schema_to_struct(vname, variant)
                for _, vname, variant in generate.composed_union_variant_items(
                    "UnionResult", "union-result.json", union, set(),
                )
            ),
            generate.union_marker_methods("UnionResult", union, "union-result.json"),
            generate.composed_union_alias_to_type("FirstResponse", "UnionResult", {}),
            generate.composed_union_alias_to_type("SecondResponse", "UnionResult", {}),
        ])
        source = textwrap.dedent(f"""
            package uniontest

            import "testing"

            {generated}

            func TestComposedUnion(t *testing.T) {{
                var first FirstResponse = WorkDone{{}}
                var second SecondResponse = &WorkFailed{{}}
                var shared UnionResult = first
                _, _ = second, shared
            }}
        """)
        with tempfile.TemporaryDirectory() as tmp:
            with open(f"{tmp}/go.mod", "w") as f:
                f.write("module uniontest\n\ngo 1.22\n")
            with open(f"{tmp}/union_test.go", "w") as f:
                f.write(source)
            subprocess.run(["go", "test", "."], cwd=tmp, check=True)


BUNDLE_PRESENT = (generate.SCRIPT_DIR / "media-buy" / "media-buy-commitment-response.json").exists()


@unittest.skipUnless(BUNDLE_PRESENT, "schema bundle has not been downloaded")
class CommitmentResponseGenerationTest(unittest.TestCase):
    """accept_proposal and buy_products, both answered by the commitment union."""

    def setUp(self):
        generate._reset_will_generate_cache()
        self.entries = {entry["name"]: entry for entry in generate.generated_schema_entries()}

    def test_both_tools_answer_with_the_commitment_union(self):
        self.assertEqual("union_interface", self.entries["MediaBuyCommitmentResponse"]["kind"])
        for tool in ("AcceptProposalResponse", "BuyProductsResponse"):
            with self.subTest(tool=tool):
                self.assertEqual("union_alias", self.entries[tool]["kind"])
                self.assertEqual("MediaBuyCommitmentResponse", self.entries[tool]["union"])
        self.assertEqual(
            ["CommittedMediaBuy", "CommitmentError", "CommitmentSubmitted"],
            [
                name for name, entry in self.entries.items()
                if entry["kind"] == "struct" and entry.get("variant")
                and entry["schema"].startswith("media-buy/media-buy-commitment-response.json#/oneOf/")
            ],
        )
        # The union is not also flattened into one struct.
        self.assertNotEqual("struct", self.entries["MediaBuyCommitmentResponse"]["kind"])

    def test_available_actions_are_the_action_object_not_the_enum(self):
        committed = self.entries["CommittedMediaBuy"]
        source = generate.schema_to_struct("CommittedMediaBuy", committed["schema_obj"])
        self.assertIn(
            'AvailableActions []CanonicalAvailableAction `json:"available_actions"`',
            source,
        )

        action = generate.schema_to_struct(
            "CanonicalAvailableAction",
            generate.load_schema("core/canonical-media-buy-action.json"),
        )
        for field in (
            'Task string `json:"task"`',
            'Action string `json:"action"`',
            'Mode CanonicalMediaBuyActionMode `json:"mode"`',
            'ApplicablePackageIDs []string `json:"applicable_package_ids,omitempty"`',
        ):
            with self.subTest(field=field):
                self.assertIn(" ".join(field.split()), " ".join(action.split()))

        # The string enum keeps its public name.
        self.assertIn("type CanonicalMediaBuyAction = string", generate.generate_enums())

    def test_commitment_union_adds_no_unreviewed_any(self):
        report = generate.any_coverage_report()
        self.assertEqual(
            [],
            [
                (r["type"], r["json"]) for r in report["records"]
                if not r["allowed"]
            ],
        )

    def test_typed_request_fields_reach_no_null_branch(self):
        # A typed Go field decodes null like omission and drops it on encode, so
        # every one of these request fields whose schema reaches a null branch
        # stays a reviewed `any`, and the struct sends the null (NullFields or
        # ClearField).
        def reaches_null(node, seen):
            if isinstance(node, list):
                return any(reaches_null(item, seen) for item in node)
            if not isinstance(node, dict):
                return False
            if node.get("type") == "null" or (
                isinstance(node.get("type"), list) and "null" in node["type"]
            ):
                return True
            ref = node.get("$ref")
            if isinstance(ref, str) and ref.endswith((
                "/media-buy/product-purchase-input.json",
                "/media-buy/package-control.json",
            )):
                return False  # these are checked as their own types below
            if isinstance(ref, str) and ref not in seen:
                seen.add(ref)
                if reaches_null(generate.resolve_ref_schema(ref), seen):
                    return True
            return any(reaches_null(value, seen) for key, value in node.items() if key != "$ref")

        for name in (
            "AcceptProposalRequest", "BuyProductsRequest", "ProductPurchaseInput",
            "ControlMediaBuyRequest", "PackageControl",
        ):
            schema = self.entries[name]["schema_obj"]
            required = generate.schema_required_names(schema)
            for json_name, prop in generate.schema_properties(schema).items():
                go_type, _ = generate.field_go_type_info(name, json_name, prop, required)
                with self.subTest(type=name, field=json_name):
                    if reaches_null(prop, set()):
                        self.assertTrue(generate.contains_dynamic_any(go_type), go_type)
                        self.assertIn((name, json_name), generate.INTENTIONAL_ANY_FIELDS)


@unittest.skipUnless(BUNDLE_PRESENT, "schema bundle has not been downloaded")
class ControlMediaBuyGenerationTest(unittest.TestCase):
    """control_media_buy, and the name core/keyword-target.json needs for it."""

    def setUp(self):
        generate._reset_will_generate_cache()
        self.entries = {entry["name"]: entry for entry in generate.generated_schema_entries()}

    def tearDown(self):
        generate._reset_will_generate_cache()

    def test_response_is_its_own_union_of_three_variants(self):
        self.assertEqual("union_interface", self.entries["ControlMediaBuyResponse"]["kind"])
        self.assertEqual(
            ["ControlApplied", "ControlError", "ControlSubmitted"],
            [
                name for name, entry in self.entries.items()
                if entry["kind"] == "struct" and entry.get("variant")
                and entry["schema"].startswith("media-buy/control-media-buy-response.json#/oneOf/")
            ],
        )

    def test_package_patches_are_typed(self):
        request = generate.schema_to_struct(
            "ControlMediaBuyRequest", self.entries["ControlMediaBuyRequest"]["schema_obj"],
        )
        self.assertIn("Packages []PackageControl", " ".join(request.split()))
        self.assertEqual("support", self.entries["PackageControl"]["section"])

    def test_keyword_target_name_clash_is_resolved_by_an_alias(self):
        # The inline items of core/targeting.json keep the exported name; the
        # file package-control.json references gets its own.
        self.assertEqual(
            "core/targeting.json#/properties/keyword_targets/items",
            self.entries["KeywordTarget"]["schema"],
        )
        self.assertEqual("core/keyword-target.json", self.entries["CanonicalKeywordTarget"]["schema"])
        self.assertEqual("CanonicalKeywordTarget", generate.REF_ALIASES["KeywordTarget"])
        for name in (
            "KeywordTarget", "KeywordTargetUpdate", "KeywordTargetRef",
            "NegativeKeywordTarget", "NegativeKeyword",
        ):
            with self.subTest(name=name):
                self.assertIn(name, self.entries)

        package = generate.schema_to_struct("PackageControl", self.entries["PackageControl"]["schema_obj"])
        for field in ("KeywordTargetsAdd", "KeywordTargetsRemove", "NegativeKeywordsAdd", "NegativeKeywordsRemove"):
            with self.subTest(field=field):
                self.assertIn(f"{field} []CanonicalKeywordTarget", " ".join(package.split()))
        targeting = generate.schema_to_struct("Targeting", self.entries["Targeting"]["schema_obj"])
        self.assertIn("KeywordTargets []KeywordTarget ", " ".join(targeting.split()))

    def test_the_two_keyword_target_schemas_have_the_same_fields(self):
        # The alias keeps two Go types for one shape, as NegativeKeyword and
        # NegativeKeywordTarget already are (there both come from one schema
        # file; here they come from two). If the shapes diverge, each type still
        # follows its own schema; this records that they match today.
        inline = self.entries["KeywordTarget"]["schema_obj"]
        file = self.entries["CanonicalKeywordTarget"]["schema_obj"]
        self.assertEqual(set(generate.schema_properties(inline)), set(generate.schema_properties(file)))
        self.assertEqual(generate.schema_required_names(inline), generate.schema_required_names(file))
        self.assertEqual(inline.get("additionalProperties"), file.get("additionalProperties"))

    def test_without_the_alias_discovery_reports_the_clash(self):
        aliases = {k: v for k, v in generate.REF_ALIASES.items() if k != "KeywordTarget"}
        with mock.patch.object(generate, "REF_ALIASES", aliases):
            generate._reset_will_generate_cache()
            with self.assertRaisesRegex(
                ValueError, "auto-discovered schema type name collision.*KeywordTarget: core/keyword-target.json",
            ):
                generate.auto_ref_schema_paths()

    def test_keyword_bid_price_is_a_pointer(self):
        source = generate.schema_to_struct(
            "CanonicalKeywordTarget", self.entries["CanonicalKeywordTarget"]["schema_obj"],
        )
        self.assertIn('BidPrice *float64 `json:"bid_price,omitempty"`', " ".join(source.split()))

    def test_nullable_request_fields_are_reviewed_any_naming_how_null_is_sent(self):
        fields = {
            ("ControlMediaBuyRequest", "daily_budget_cap"),
            ("ControlMediaBuyRequest", "frequency_cap"),
            ("ControlMediaBuyRequest", "budget_cap_timezone"),
            ("ControlMediaBuyRequest", "bidding"),
            ("PackageControl", "budget"),
            ("PackageControl", "daily_budget_cap"),
            ("PackageControl", "min_spend_target"),
            ("PackageControl", "bidding"),
            ("PackageControl", "targeting_overlay"),
        }
        for key in sorted(fields):
            with self.subTest(field=key):
                reason = generate.INTENTIONAL_ANY_FIELDS[key]
                self.assertTrue("NullFields" in reason or "ClearField" in reason, reason)
                entry = self.entries[key[0]]
                prop = generate.schema_properties(entry["schema_obj"])[key[1]]
                go_type, _ = generate.field_go_type_info(
                    key[0], key[1], prop, generate.schema_required_names(entry["schema_obj"]),
                )
                self.assertEqual("any", go_type)

    def test_total_budget_reuses_the_media_buy_budget_type(self):
        key = ("ControlMediaBuyRequest", "total_budget")
        self.assertEqual("MediaBuyBudget", generate.CROSS_TYPE_INLINE_HINTS[key])
        self.assertEqual("*MediaBuyBudget", generate.INLINE_TYPE_HINTS[key])
        request = generate.schema_to_struct(
            "ControlMediaBuyRequest", self.entries["ControlMediaBuyRequest"]["schema_obj"],
        )
        self.assertIn('TotalBudget *MediaBuyBudget `json:"total_budget,omitempty"`', " ".join(request.split()))

    def test_optional_request_numbers_keep_an_explicit_zero(self):
        request = generate.schema_to_struct(
            "ControlMediaBuyRequest", self.entries["ControlMediaBuyRequest"]["schema_obj"],
        )
        package = generate.schema_to_struct("PackageControl", self.entries["PackageControl"]["schema_obj"])
        self.assertIn('AdcpMajorVersion *int `json:"adcp_major_version,omitempty"`', " ".join(request.split()))
        self.assertIn('Impressions *float64 `json:"impressions,omitempty"`', " ".join(package.split()))

    def test_control_media_buy_adds_no_unreviewed_any(self):
        report = generate.any_coverage_report()
        self.assertEqual(
            [],
            [
                (r["type"], r["json"]) for r in report["records"]
                if r["type"] in {
                    "ControlMediaBuyRequest", "PackageControl", "CanonicalKeywordTarget",
                    "ControlApplied", "ControlError", "ControlSubmitted",
                } and not r["allowed"]
            ],
        )


class ObjectRefScalarAliasGuardTest(unittest.TestCase):
    """adcp-go#564 check 3: an object $ref must not become a scalar alias."""

    ACTION_REF = "https://adcontextprotocol.org/schemas/3.2.2/core/canonical-media-buy-action.json"

    def setUp(self):
        generate._reset_will_generate_cache()
        del generate._OBJECT_REF_ALIAS_VIOLATIONS[:]

    def tearDown(self):
        generate._reset_will_generate_cache()
        del generate._OBJECT_REF_ALIAS_VIOLATIONS[:]

    def object_ref_schema(self, name="Shape"):
        return {"type": "object", "properties": {"id": {"type": "string"}}}

    def test_object_ref_resolving_to_an_alias_name_is_reported(self):
        schema = {"properties": {"things": {"type": "array", "items": {"$ref": "/schemas/3.2.2/core/shape.json"}}}}

        with (
            mock.patch.object(generate, "resolve_ref_schema", return_value=self.object_ref_schema()),
            mock.patch.object(generate, "scalar_alias_go_names", return_value={"Shape"}),
        ):
            violations = generate.object_ref_scalar_alias_violations("Holder", schema)

        self.assertEqual(
            [{
                "type": "Holder",
                "json": "things",
                "ref": "/schemas/3.2.2/core/shape.json",
                "go_type": "Shape",
            }],
            violations,
        )

    def test_guard_covers_every_way_a_field_binds_a_ref(self):
        ref = {"$ref": "/schemas/3.2.2/core/shape.json"}
        schema = {
            "properties": {
                "direct": ref,
                "items": {"type": "array", "items": ref},
                "map": {"type": "object", "additionalProperties": ref},
                "validation_only_allof": {"allOf": [ref, {"not": {"required": ["id"]}}]},
            },
        }

        with (
            mock.patch.object(generate, "resolve_ref_schema", return_value=self.object_ref_schema()),
            mock.patch.object(generate, "scalar_alias_go_names", return_value={"Shape"}),
        ):
            violations = generate.object_ref_scalar_alias_violations("Holder", schema)

        self.assertEqual(
            ["direct", "items", "map", "validation_only_allof"],
            [v["json"] for v in violations],
        )

    def test_guard_ignores_what_is_not_an_object_bound_to_an_alias(self):
        ref = {"$ref": "/schemas/3.2.2/core/shape.json"}
        enum_ref = {"$ref": "/schemas/3.2.2/enums/shape.json"}
        schema = {
            "properties": {
                "object_with_own_name": ref,
                "enum": enum_ref,
                "oneOf_is_any": {"oneOf": [ref, {"type": "string"}]},
                "hinted": ref,
            },
        }
        string_schema = {"type": "string", "enum": ["a"]}

        with mock.patch.object(generate, "scalar_alias_go_names", return_value={"Other"}):
            with mock.patch.object(generate, "resolve_ref_schema", return_value=self.object_ref_schema()):
                self.assertEqual([], generate.object_ref_scalar_alias_violations("Holder", schema))

        with mock.patch.object(generate, "scalar_alias_go_names", return_value={"Shape"}):
            # An enum $ref is meant to be the enum.
            with mock.patch.object(generate, "resolve_ref_schema", return_value=string_schema):
                self.assertEqual([], generate.object_ref_scalar_alias_violations("Holder", schema))
            # A field with an explicit INLINE_TYPE_HINTS entry names its own type.
            with (
                mock.patch.object(generate, "resolve_ref_schema", return_value=self.object_ref_schema()),
                mock.patch.dict(generate.INLINE_TYPE_HINTS, {("Holder", "hinted"): "Own"}),
            ):
                reported = {v["json"] for v in generate.object_ref_scalar_alias_violations("Holder", schema)}
            self.assertEqual({"object_with_own_name"}, reported)

    def test_generation_fails_when_a_struct_binds_an_object_ref_to_an_alias(self):
        schema = {"properties": {"things": {"type": "array", "items": {"$ref": "/schemas/3.2.2/core/shape.json"}}}}

        with (
            mock.patch.object(generate, "resolve_ref_schema", return_value=self.object_ref_schema()),
            mock.patch.object(generate, "scalar_alias_go_names", return_value={"Shape"}),
        ):
            generate.schema_to_struct("Holder", schema)

        with self.assertRaisesRegex(ValueError, r"Holder\.things references /schemas/3\.2\.2/core/shape\.json"):
            generate.raise_on_object_ref_scalar_alias_violations()
        # The list is cleared once reported.
        generate.raise_on_object_ref_scalar_alias_violations()

    @unittest.skipUnless(BUNDLE_PRESENT, "schema bundle has not been downloaded")
    def test_the_canonical_action_object_does_not_bind_to_the_enum_name(self):
        schema = {"properties": {"available_actions": {"type": "array", "items": {"$ref": self.ACTION_REF}}}}

        self.assertEqual([], generate.object_ref_scalar_alias_violations("CommittedMediaBuy", schema))

        # Without the REF_ALIASES entry the object resolves to the string enum's
        # name, which is the bug the guard exists for.
        aliases = {k: v for k, v in generate.REF_ALIASES.items() if k != "CanonicalMediaBuyAction"}
        with mock.patch.object(generate, "REF_ALIASES", aliases):
            violations = generate.object_ref_scalar_alias_violations("CommittedMediaBuy", schema)
        self.assertEqual(
            [("CommittedMediaBuy", "available_actions", "CanonicalMediaBuyAction")],
            [(v["type"], v["json"], v["go_type"]) for v in violations],
        )

    @unittest.skipUnless(BUNDLE_PRESENT, "schema bundle has not been downloaded")
    def test_generation_fails_on_the_pre_fix_tables(self):
        aliases = {k: v for k, v in generate.REF_ALIASES.items() if k != "CanonicalMediaBuyAction"}
        with (
            mock.patch.object(generate, "REF_ALIASES", aliases),
            mock.patch.object(generate, "KNOWN_TYPES", set(generate.KNOWN_TYPES) | {"CanonicalMediaBuyAction"}),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            generate._reset_will_generate_cache()
            with self.assertRaisesRegex(
                ValueError, r"CommittedMediaBuy\.available_actions references .*canonical-media-buy-action\.json",
            ):
                generate.generate()

    @unittest.skipUnless(BUNDLE_PRESENT, "schema bundle has not been downloaded")
    def test_current_tables_generate_cleanly(self):
        with contextlib.redirect_stdout(io.StringIO()):
            generate.generate()

    def test_scalar_alias_names_include_enums_and_scalar_types(self):
        names = generate.scalar_alias_go_names()

        self.assertTrue({"string", "int", "float64", "bool"} <= names)
        self.assertIn("OptimizationMetric", names)  # inline enum
        if BUNDLE_PRESENT:
            self.assertIn("CanonicalMediaBuyAction", names)
            self.assertIn("Pacing", names)
            self.assertNotIn("CanonicalProposal", names)


class PackageSchemaOwnershipTest(unittest.TestCase):
    def assert_generated_struct_fields(self, schema_path, type_name, expected_fields):
        schema = generate.load_schema(schema_path)
        generated = generate.schema_to_struct(type_name, schema)

        self.assertNotIn("BuyerRef", generated)
        self.assertNotIn("buyer_ref", generated)
        for field in expected_fields:
            with self.subTest(type_name=type_name, field=field):
                self.assertIn(field, generated)

    def test_package_input_is_schema_owned(self):
        self.assert_generated_struct_fields(
            "media-buy/package-request.json",
            "PackageInput",
            [
                "FormatIDs []FormatRef `json:\"format_ids,omitempty\"`",
                "Paused *bool `json:\"paused,omitempty\"`",
                "Catalogs []Catalog `json:\"catalogs,omitempty\"`",
                "OptimizationGoals []OptimizationGoal `json:\"optimization_goals,omitempty\"`",
                "CreativeAssignments []CreativeAssignment `json:\"creative_assignments,omitempty\"`",
                "Creatives []CreativeAsset `json:\"creatives,omitempty\"`",
                "BidPrice *float64 `json:\"bid_price,omitempty\"`",
                "Impressions *float64 `json:\"impressions,omitempty\"`",
                "Ext any `json:\"ext,omitempty\"`",
            ],
        )

    def test_package_update_is_schema_owned(self):
        self.assert_generated_struct_fields(
            "media-buy/package-update.json",
            "PackageUpdate",
            [
                "Paused *bool `json:\"paused,omitempty\"`",
                "Canceled *bool `json:\"canceled,omitempty\"`",
                "Catalogs []Catalog `json:\"catalogs,omitempty\"`",
                "OptimizationGoals []OptimizationGoal `json:\"optimization_goals,omitempty\"`",
                "KeywordTargetsAdd []KeywordTargetUpdate `json:\"keyword_targets_add,omitempty\"`",
                "KeywordTargetsRemove []KeywordTargetRef `json:\"keyword_targets_remove,omitempty\"`",
                "NegativeKeywordsAdd []KeywordTargetRef `json:\"negative_keywords_add,omitempty\"`",
                "NegativeKeywordsRemove []KeywordTargetRef `json:\"negative_keywords_remove,omitempty\"`",
                "CreativeAssignments []CreativeAssignment `json:\"creative_assignments,omitempty\"`",
                "Creatives []CreativeAsset `json:\"creatives,omitempty\"`",
                "Budget *float64 `json:\"budget,omitempty\"`",
                "BidPrice *float64 `json:\"bid_price,omitempty\"`",
                "Impressions *float64 `json:\"impressions,omitempty\"`",
                "Ext any `json:\"ext,omitempty\"`",
            ],
        )


def outcome_union_schema(**overrides):
    """The shape of list_products' response: one set of top-level properties and
    a oneOf whose branches only switch required and `not: {required}`."""
    schema = {
        "$id": "https://example.test/schemas/test/media-buy/list-things-response.json",
        "type": "object",
        "discriminator": {"propertyName": "outcome"},
        "properties": {
            "outcome": {"type": "string", "enum": ["listed", "unchanged"], "description": "Which shape this is."},
            "products": {"type": "array", "items": {"type": "string"}},
            "feed_version": {"type": "string"},
            "cache_scope": {"type": "string", "enum": ["public", "account"]},
            "next_cursor": {"type": "string"},
        },
        "oneOf": [
            {
                "properties": {"outcome": {"type": "string", "const": "listed"}},
                "required": ["outcome", "products", "feed_version", "cache_scope"],
            },
            {
                "properties": {"outcome": {"type": "string", "const": "unchanged"}},
                "required": ["outcome", "feed_version", "cache_scope"],
                "not": {"required": ["products"]},
            },
        ],
        "additionalProperties": False,
    }
    schema.update(overrides)
    return schema


class FlatRequiredUnionTest(SchemaFixtureCase):
    """A top-level response oneOf that only switches required fields is one flat
    struct with a Validate; every other oneOf keeps its existing path."""

    ENVELOPES = {
        "core/protocol-envelope.json": {
            "type": "object",
            "properties": {
                "status": {"type": "string"},
                "message": {"type": "string"},
            },
            "required": ["status"],
        },
        "core/version-envelope.json": {
            "type": "object",
            "properties": {"adcp_version": {"type": "string"}},
        },
    }

    def install_response(self, schema, extra=None):
        schemas = {"media-buy/list-things-response.json": schema, **self.ENVELOPES, **(extra or {})}
        self.install_schema_fixture(schemas, tool=["media-buy/list-things-response.json"])

        def resolve_ref_schema(ref):
            path = generate.ref_to_schema_path(ref)
            return schemas[path] if path else None

        patcher = mock.patch.object(generate, "resolve_ref_schema", side_effect=resolve_ref_schema)
        patcher.start()
        self.addCleanup(patcher.stop)

    def envelope_allof(self, *paths):
        return [{"$ref": f"/schemas/test/{path}"} for path in paths]

    def test_the_list_products_shape_is_recognised(self):
        spec = generate.flat_required_union(outcome_union_schema())

        self.assertEqual("outcome", spec["discriminator"])
        self.assertEqual(["listed", "unchanged"], spec["enum"])
        self.assertEqual(["outcome", "feed_version", "cache_scope"], spec["shared_required"])
        self.assertEqual(
            [
                {"value": "listed", "required": ["products"], "forbidden": []},
                {"value": "unchanged", "required": [], "forbidden": ["products"]},
            ],
            spec["branches"],
        )

    def test_it_becomes_one_struct_with_a_typed_discriminator(self):
        self.install_response(outcome_union_schema())
        entries = {e["name"]: e for e in generate.generated_schema_entries()}
        entry = entries["ListThingsResponse"]
        self.assertEqual("struct", entry["kind"])
        self.assertIsNotNone(entry["flat_union"])
        # No union interface and no variant structs.
        self.assertEqual(["ListThingsResponse"], list(entries))

        source = generate.schema_to_struct("ListThingsResponse", entry["schema_obj"])
        flat = " ".join(source.split())
        # What every branch requires is required; what only one branch requires
        # stays optional in Go, and Validate carries the rest.
        self.assertIn('Outcome ListThingsResponseOutcome `json:"outcome"`', flat)
        self.assertIn('FeedVersion string `json:"feed_version"`', flat)
        self.assertIn('CacheScope string `json:"cache_scope"`', flat)
        self.assertIn('Products []string `json:"products,omitzero"`', flat)
        self.assertIn('NextCursor string `json:"next_cursor,omitempty"`', flat)

        with mock.patch.object(generate, "SCRIPT_DIR", Path("/nonexistent")), \
                mock.patch.object(generate, "INLINE_ENUM_TYPES", OrderedDict()):
            enums = generate.generate_enums()
        self.assertIn("type ListThingsResponseOutcome = string", enums)
        self.assertIn('ListThingsResponseOutcomeListed ListThingsResponseOutcome = "listed"', " ".join(enums.split()))
        self.assertIn("func ParseListThingsResponseOutcome(", enums)

    def test_validate_states_each_branch(self):
        schema = outcome_union_schema()
        spec = generate.flat_required_union(schema)
        self.install_response(schema)
        source = generate.flat_union_methods("ListThingsResponse", schema, spec)

        self.assertIn("func (r ListThingsResponse) Validate(opts ...ValidationOption) []ValidationIssue {", source)
        for shared in ("Outcome", "FeedVersion", "CacheScope"):
            self.assertIn(f'if r.{shared} == "" {{', source)
        branch = lambda value: source.split(f"case ListThingsResponseOutcome{value}:")[1].split("case ", 1)[0].split("default:")[0]
        self.assertIn('if r.Products == nil {\n\t\t\tissues = appendRequired(issues, "products")', branch("Listed"))
        self.assertNotIn("appendUnsupportedIfSet", branch("Listed"))
        self.assertIn('appendUnsupportedIfSet(issues, "products", r.Products != nil)', branch("Unchanged"))
        self.assertNotIn("appendRequired", branch("Unchanged"))
        self.assertIn("cfg.strictEnums", source)

    def test_a_conditional_slice_is_omitzero_and_documented(self):
        # omitzero drops nil and keeps a non-nil empty slice as []; omitempty
        # would drop both. There is no MarshalJSON, which an embedding type
        # would promote and lose its own fields to.
        schema = outcome_union_schema()
        spec = generate.flat_required_union(schema)
        self.install_response(schema)
        struct = generate.schema_to_struct("ListThingsResponse", schema)
        self.assertIn('Products []string `json:"products,omitzero"`', " ".join(struct.split()))
        self.assertIn(
            "// For listed, send a non-nil empty slice for an empty value; "
            "nil omits the key and Validate reports it.",
            struct,
        )
        # Only the fields the branches switch; a plain optional slice is omitempty.
        plain = outcome_union_schema()
        plain["properties"]["tags"] = {"type": "array", "items": {"type": "string"}}
        self.install_response(plain)
        self.assertIn(
            'Tags []string `json:"tags,omitempty"`',
            " ".join(generate.schema_to_struct("ListThingsResponse", plain).split()),
        )
        source = generate.flat_union_methods("ListThingsResponse", schema, spec)
        self.assertNotIn("MarshalJSON", source)
        self.assertNotIn("MarshalJSON", struct)

        # A scalar that only some branches require gets no omitzero.
        scalar = outcome_union_schema()
        scalar["properties"]["products"] = {"type": "string"}
        self.install_response(scalar)
        flat = " ".join(generate.schema_to_struct("ListThingsResponse", scalar).split())
        self.assertIn('Products string `json:"products,omitempty"`', flat)
        self.assertNotIn("non-nil empty", flat)

    def test_validate_documents_presence_and_checks_strict_enums(self):
        schema = outcome_union_schema()
        spec = generate.flat_required_union(schema)
        self.install_response(schema)
        source = generate.flat_union_methods("ListThingsResponse", schema, spec)

        self.assertIn("An empty string counts as missing", source)
        self.assertIn("stricter than the schema", source)
        self.assertIn("a nil slice or map is missing, an empty one is", source)
        # A plain string field with an enum is checked under WithStrictEnums only.
        self.assertIn(
            'if cfg.strictEnums && r.CacheScope != "" {\n\t\tswitch r.CacheScope {\n'
            '\t\tcase "public", "account":\n\t\tdefault:\n'
            '\t\t\tissues = appendUnknownEnum(issues, "cache_scope")',
            source,
        )
        # The discriminator has its own typed check; other fields have no enum.
        self.assertEqual(1, source.count("appendUnknownEnum"))
        self.assertNotIn('r.Outcome != "" {\n\t\tswitch', source)

    def test_a_required_scalar_that_go_cannot_tell_from_absent_is_refused(self):
        schema = outcome_union_schema()
        # A lower bound of 1 keeps it a value number: one that may be 0 is a pointer.
        schema["properties"]["total"] = {"type": "integer", "minimum": 1}
        schema["oneOf"][0]["required"].append("total")
        self.install_response(schema)

        with self.assertRaisesRegex(ValueError, "ListThingsResponse.total is int"):
            generate.flat_union_methods(
                "ListThingsResponse", schema, generate.flat_required_union(schema),
            )

    def test_it_tolerates_a_top_level_allof_composing_the_envelopes(self):
        # 3.3.0-beta.3 composes core/protocol-envelope.json into every task
        # response (adcp#8547); 3.2.2 pairs it with core/version-envelope.json.
        for paths in (
            ("core/protocol-envelope.json",),
            ("core/version-envelope.json", "core/protocol-envelope.json"),
        ):
            with self.subTest(allof=paths):
                schema = outcome_union_schema(allOf=self.envelope_allof(*paths))
                self.install_response(schema)

                spec = generate.flat_required_union(schema)
                self.assertIsNotNone(spec)
                self.assertEqual(["outcome", "feed_version", "cache_scope"], spec["shared_required"])

                entries = {e["name"]: e for e in generate.generated_schema_entries()}
                self.assertEqual("struct", entries["ListThingsResponse"]["kind"])
                flat = " ".join(generate.schema_to_struct(
                    "ListThingsResponse", entries["ListThingsResponse"]["schema_obj"],
                ).split())
                # The envelope's fields join the struct, as on every other response,
                # and its required `status` is required.
                self.assertIn('Status string `json:"status"`', flat)
                self.assertIn('Message string `json:"message,omitempty"`', flat)
                self.assertIn('Outcome ListThingsResponseOutcome `json:"outcome"`', flat)
                self.assertIn('Products []string `json:"products,omitzero"`', flat)
                # And the rules are unchanged.
                source = generate.flat_union_methods("ListThingsResponse", schema, spec)
                self.assertIn('appendUnsupportedIfSet(issues, "products", r.Products != nil)', source)

    def test_any_other_allof_entry_keeps_it_off_the_rule(self):
        for entry in (
            {"$ref": "/schemas/test/core/other.json"},
            {"if": {"required": ["x"]}, "then": {"required": ["y"]}},
            {"$ref": "/schemas/test/core/protocol-envelope.json", "description": "extra keyword"},
        ):
            with self.subTest(entry=entry):
                self.install_response(
                    outcome_union_schema(allOf=[entry]), extra={"core/other.json": {"type": "object"}},
                )
                self.assertIsNone(generate.flat_required_union(outcome_union_schema(allOf=[entry])))

    def test_each_departure_from_the_shape_is_not_the_rule(self):
        def mutated(mutate):
            schema = outcome_union_schema()
            mutate(schema)
            return schema

        cases = {
            # list_account_changes: a branch declares a property of its own.
            "a branch adds a property": mutated(lambda s: s["oneOf"][1]["properties"].update({"errors": {"minItems": 1}})),
            # get_reporting_status: titled branches that nest their own oneOf.
            "a branch nests a oneOf": mutated(lambda s: s["oneOf"][0].update({"oneOf": [{"required": ["products"]}]})),
            "a branch has an if": mutated(lambda s: s["oneOf"][0].update({"if": {"required": ["products"]}})),
            "no discriminator": mutated(lambda s: s.pop("discriminator")),
            "discriminator is not a property": mutated(lambda s: s.update({"discriminator": {"propertyName": "kind"}})),
            "discriminator has no enum": mutated(lambda s: s["properties"]["outcome"].pop("enum")),
            "a branch constant is outside the enum": mutated(lambda s: s["oneOf"][1]["properties"]["outcome"].update({"const": "other"})),
            "a branch constant repeats": mutated(lambda s: s["oneOf"][1]["properties"]["outcome"].update({"const": "listed"})),
            "an enum value has no branch": mutated(lambda s: s["properties"]["outcome"]["enum"].append("expired")),
            "a branch does not require the discriminator": mutated(lambda s: s["oneOf"][1].update({"required": ["feed_version"]})),
            "a branch requires an undeclared field": mutated(lambda s: s["oneOf"][0]["required"].append("ghost")),
            "not carries more than required": mutated(lambda s: s["oneOf"][1]["not"].update({"properties": {"products": {}}})),
            "not forbids an undeclared field": mutated(lambda s: s["oneOf"][1].update({"not": {"required": ["ghost"]}})),
            "a branch is not an object": mutated(lambda s: s["oneOf"].append(True)),
            "one branch only": mutated(lambda s: s.update({"oneOf": s["oneOf"][:1]})),
            "a top-level anyOf": mutated(lambda s: s.update({"anyOf": [{"required": ["products"]}]})),
            # A keyword the generator does not model is a rule Validate would
            # not enforce, so the match refuses it (array-form dependencies are
            # modelled: see FlatUnionDependenciesTest).
            "schema-form dependencies": mutated(lambda s: s.update({"dependencies": {"next_cursor": {"required": ["products"]}}})),
            "dependencies on an undeclared key": mutated(lambda s: s.update({"dependencies": {"ghost": ["products"]}})),
            "dependencies requiring an undeclared field": mutated(lambda s: s.update({"dependencies": {"next_cursor": ["ghost"]}})),
            "dependencies that are not an object": mutated(lambda s: s.update({"dependencies": ["products"]})),
            "dependencies with a non-array value": mutated(lambda s: s.update({"dependencies": {"next_cursor": "products"}})),
            "a top-level if/then": mutated(lambda s: s.update({"if": {"required": ["products"]}, "then": {"required": ["feed_version"]}})),
            "patternProperties": mutated(lambda s: s.update({"patternProperties": {"^x_": {}}})),
            "propertyNames": mutated(lambda s: s.update({"propertyNames": {"maxLength": 40}})),
            "minProperties": mutated(lambda s: s.update({"minProperties": 2})),
            "a top-level not that forbids a declared property": mutated(lambda s: s.update({"not": {"anyOf": [{"required": ["next_cursor"]}]}})),
            "a top-level not of another shape": mutated(lambda s: s.update({"not": {"properties": {"outcome": {"const": "x"}}}})),
            "an allOf ref with a fragment": mutated(lambda s: s.update({"allOf": [{"$ref": "/schemas/test/core/protocol-envelope.json#/properties/status"}]})),
            "type is not object": mutated(lambda s: s.update({"type": "array"})),
            "no oneOf": mutated(lambda s: s.pop("oneOf")),
        }
        self.install_response(outcome_union_schema())
        for name, schema in cases.items():
            with self.subTest(name):
                self.assertIsNone(generate.flat_required_union(schema))

    def test_a_request_never_takes_the_rule(self):
        self.install_schema_fixture(
            {"media-buy/list-things-request.json": outcome_union_schema()},
            tool=["media-buy/list-things-request.json"],
        )
        self.assertEqual([], generate.flat_union_tool_responses())
        # It takes the request path, which refuses a top-level oneOf.
        with self.assertRaisesRegex(ValueError, "top-level tool oneOf request"):
            list(generate.generated_schema_entries())

    def test_what_the_rule_may_ignore_at_the_top_level(self):
        # 3.2.2 list-products-response: additionalProperties, annotations, and a
        # `not` that forbids fields the schema does not declare.
        schema = outcome_union_schema(**{
            "title": "List Things", "description": "d", "x-status": "stable", "examples": [],
            "$schema": "http://json-schema.org/draft-07/schema#",
            "not": {"anyOf": [{"required": ["proposals"]}, {"required": ["pagination"]}]},
        })
        self.assertIsNotNone(generate.flat_required_union(schema))
        self.assertIsNotNone(generate.flat_required_union(outcome_union_schema(
            **{"not": {"required": ["proposals"]}},
        )))

    def test_the_required_set_follows_the_tool_response_gate(self):
        # Shared requirements reach the struct only for a schema that is a
        # TOOL_SCHEMAS response, the same gate that emits the enum and Validate.
        self.install_response(outcome_union_schema())
        self.assertEqual(
            {"outcome", "feed_version", "cache_scope"},
            generate.schema_required_names(outcome_union_schema()),
        )
        elsewhere = outcome_union_schema(**{"$id": "https://example.test/schemas/test/core/thing.json"})
        self.assertIsNotNone(generate.flat_required_union(elsewhere))
        self.assertEqual(set(), generate.schema_required_names(elsewhere))
        anonymous = outcome_union_schema()
        del anonymous["$id"]
        self.assertEqual(set(), generate.schema_required_names(anonymous))
        self.assertIsNone(generate.tool_flat_union("media-buy/list-things-response.json", anonymous))

    def dependency_schema(self):
        schema = outcome_union_schema()
        schema["properties"]["collections"] = {"type": "array", "items": {"type": "string"}}
        schema["dependencies"] = {"collections": ["products"]}
        return schema

    def test_array_dependencies_are_modelled(self):
        schema = self.dependency_schema()
        self.install_response(schema)
        spec = generate.flat_required_union(schema)
        self.assertEqual([{"key": "collections", "required": ["products"]}], spec["dependencies"])
        # Both names matter to presence, so both are omitzero.
        struct = " ".join(generate.schema_to_struct("ListThingsResponse", schema).split())
        self.assertIn('Collections []string `json:"collections,omitzero"`', struct)
        self.assertIn('Products []string `json:"products,omitzero"`', struct)

        source = generate.flat_union_methods("ListThingsResponse", schema, spec)
        self.assertIn("// collections present requires products", source)
        self.assertIn(
            'if r.Collections != nil {\n\t\tif r.Products == nil && !reported("products") {\n'
            '\t\t\tissues = appendRequired(issues, "products")',
            source,
        )
        # Checked after the branches.
        self.assertLess(source.index("switch r.Outcome"), source.index("if r.Collections != nil"))

        # No dependencies, no dependency code.
        plain = generate.flat_union_methods(
            "ListThingsResponse", outcome_union_schema(),
            generate.flat_required_union(outcome_union_schema()),
        )
        self.assertNotIn("reported", plain)

    @unittest.skipUnless(shutil.which("go"), "go command not found")
    def test_dependencies_validate_at_runtime_and_agree_with_the_schema(self):
        schema = self.dependency_schema()
        self.install_response(schema)
        spec = generate.flat_required_union(schema)
        base = {"feed_version": "f", "cache_scope": "public"}
        cases = [
            ("key with its dependent", {**base, "outcome": "listed", "collections": ["c"], "products": []}, []),
            ("neither", {**base, "outcome": "listed", "products": []}, []),
            ("dependent without the key", {**base, "outcome": "unchanged"}, []),
            # listed already reports products, so it is not reported twice.
            ("key without the dependent, listed", {**base, "outcome": "listed", "collections": ["c"]},
             ["products:REQUIRED_FIELD"]),
            ("key without the dependent, unchanged", {**base, "outcome": "unchanged", "collections": ["c"]},
             ["products:REQUIRED_FIELD"]),
            # An empty key is still present.
            ("empty key without the dependent", {**base, "outcome": "listed", "collections": []},
             ["products:REQUIRED_FIELD"]),
            ("key with the dependent, unchanged", {**base, "outcome": "unchanged", "collections": ["c"], "products": []},
             ["products:UNSUPPORTED_FIELD"]),
        ]
        # An outcome outside the enum runs no branch; the dependency still holds
        # (the schema rejects the outcome itself, so it is not compared).
        unknown = ("unknown outcome", {**base, "outcome": "partial", "collections": ["c"]}, ["products:REQUIRED_FIELD"])

        generated = "\n".join([
            generate.enum_to_type("ListThingsResponseOutcome", "", spec["enum"]),
            generate.schema_to_struct("ListThingsResponse", schema),
            generate.flat_union_methods("ListThingsResponse", schema, spec),
        ])
        program = textwrap.dedent("""
            package main

            import (
                "encoding/json"
                "fmt"
                "os"
            )

            type ValidationIssue struct{ Field, Code, Message string }
            type validationConfig struct{ strictEnums bool }
            type ValidationOption func(*validationConfig)

            func newValidationConfig(opts []ValidationOption) validationConfig {
                var c validationConfig
                for _, o := range opts {
                    o(&c)
                }
                return c
            }
            func appendRequired(i []ValidationIssue, f string) []ValidationIssue {
                return append(i, ValidationIssue{f, "REQUIRED_FIELD", ""})
            }
            func appendUnsupportedIfSet(i []ValidationIssue, f string, set bool) []ValidationIssue {
                if !set {
                    return i
                }
                return append(i, ValidationIssue{f, "UNSUPPORTED_FIELD", ""})
            }
            func appendUnknownEnum(i []ValidationIssue, f string) []ValidationIssue {
                return append(i, ValidationIssue{f, "UNKNOWN_ENUM_VALUE", ""})
            }
            func appendUnknownVariant(i []ValidationIssue, f string) []ValidationIssue {
                return append(i, ValidationIssue{f, "UNKNOWN_VARIANT", ""})
            }

            """) + generated + textwrap.dedent("""

            func main() {
                raw, err := os.ReadFile("cases.json")
                if err != nil {
                    panic(err)
                }
                var cases []json.RawMessage
                if err := json.Unmarshal(raw, &cases); err != nil {
                    panic(err)
                }
                out := [][]string{}
                for _, c := range cases {
                    var r ListThingsResponse
                    if err := json.Unmarshal(c, &r); err != nil {
                        panic(err)
                    }
                    got := []string{}
                    for _, i := range r.Validate() {
                        got = append(got, i.Field+":"+i.Code)
                    }
                    out = append(out, got)
                }
                if err := json.NewEncoder(os.Stdout).Encode(out); err != nil {
                    panic(err)
                }
                _ = fmt.Sprint()
            }
        """)
        every = cases + [unknown]
        with tempfile.TemporaryDirectory() as tmp:
            with open(f"{tmp}/go.mod", "w") as f:
                f.write("module deptest\n\ngo 1.22\n")
            with open(f"{tmp}/main.go", "w") as f:
                f.write(program)
            with open(f"{tmp}/cases.json", "w") as f:
                json.dump([instance for _, instance, _ in every], f)
            result = subprocess.run(
                ["go", "run", "."], cwd=tmp, check=True, capture_output=True, text=True,
            )
        got = json.loads(result.stdout)
        for (name, instance, want), issues in zip(every, got):
            with self.subTest(name):
                self.assertEqual(want, issues)

        # Where the schema can judge the instance, it agrees: valid exactly when
        # Validate reports nothing. (Needs the jsonschema package, which CI's
        # python does not install; the expectations above hold without it.)
        try:
            import jsonschema
        except ImportError:
            return
        validator = jsonschema.Draft7Validator(schema)
        for (name, instance, want), issues in zip(cases, got):
            with self.subTest(schema=name):
                self.assertEqual(validator.is_valid(instance), not issues, instance)


@unittest.skipUnless(BUNDLE_PRESENT, "schema bundle has not been downloaded")
class ListProductsGenerationTest(unittest.TestCase):
    """list_products, and the two responses the flat-union rule must not catch."""

    def setUp(self):
        generate._reset_will_generate_cache()

    def tearDown(self):
        generate._reset_will_generate_cache()

    def entries(self):
        return {entry["name"]: entry for entry in generate.generated_schema_entries()}

    def test_the_response_is_one_flat_struct(self):
        entries = self.entries()
        response = entries["ListProductsResponse"]
        self.assertEqual("struct", response["kind"])
        self.assertEqual("outcome", response["flat_union"]["discriminator"])
        self.assertEqual(
            ["outcome", "feed_version", "cache_scope"], response["flat_union"]["shared_required"],
        )
        self.assertEqual(
            [("listed", ["products"], []), ("unchanged", [], ["products"])],
            [(b["value"], b["required"], b["forbidden"]) for b in response["flat_union"]["branches"]],
        )
        # No union interface and no variant structs beside it.
        self.assertEqual(
            [],
            [n for n in entries if n.startswith("ListProducts") and n not in (
                "ListProductsRequest", "ListProductsResponse", "ListProductsIncompleteItem",
                # 3.3 adds execution_readiness, an object with its own fields.
                "ListProductsExecutionReadiness",
            )],
        )
        source = " ".join(generate.schema_to_struct("ListProductsResponse", response["schema_obj"]).split())
        for field in (
            'Outcome ListProductsResponseOutcome `json:"outcome"`',
            'Products []CanonicalProduct `json:"products,omitzero"`',
            'FeedVersion string `json:"feed_version"`',
            'CacheScope string `json:"cache_scope"`',
            'Incomplete []ListProductsIncompleteItem `json:"incomplete,omitempty"`',
        ):
            with self.subTest(field=field):
                self.assertIn(field, source)

    def test_the_request_is_typed_where_the_response_of_its_peers_is_not(self):
        request = generate.schema_to_struct(
            "ListProductsRequest", self.entries()["ListProductsRequest"]["schema_obj"],
        )
        flat = " ".join(request.split())
        self.assertIn('AdcpMajorVersion *int `json:"adcp_major_version,omitempty"`', flat)
        self.assertIn('Fields []ProductField `json:"fields,omitempty"`', flat)
        enums = generate.generate_enums()
        self.assertIn("type ProductField = string", enums)
        items = generate.load_schema("media-buy/product-fields.json")["items"]["enum"]
        declared = re.findall(r'^\tProductField\w+ +ProductField = "([^"]+)"$', enums, re.MULTILINE)
        self.assertEqual(items, declared)

    def test_the_new_types_add_no_unreviewed_any(self):
        report = generate.any_coverage_report()
        self.assertEqual(
            [],
            [
                (r["type"], r["json"]) for r in report["records"]
                if r["type"] in ("ListProductsRequest", "ListProductsResponse", "ListProductsIncompleteItem")
                and not r["allowed"]
            ],
        )

    def test_incomplete_has_its_own_item_type(self):
        # list_products' incomplete.scope has no `proposals` value, so the item is
        # not GetProductsIncompleteItem; their enums differ and lint compares only
        # property names.
        scopes = lambda path: generate.load_schema_spec(path)["properties"]["scope"]["enum"]
        self.assertNotEqual(
            scopes("media-buy/list-products-response.json#/properties/incomplete/items"),
            scopes("media-buy/get-products-response.json#/properties/incomplete/items"),
        )
        self.assertEqual(
            "ListProductsIncompleteItem",
            generate.INLINE_TYPE_HINTS[("ListProductsResponse", "incomplete")],
        )

    def test_the_rule_catches_only_list_products(self):
        # Recursive, so nested schemas (core/assets/*, core/requirements/*, ...)
        # are swept too; bundled/ and mcp/ hold copies of the same schemas.
        matches = sorted(
            str(path.relative_to(generate.SCRIPT_DIR))
            for path in generate.SCRIPT_DIR.rglob("*.json")
            if path.relative_to(generate.SCRIPT_DIR).parts[0] not in ("bundled", "mcp")
            and generate.flat_required_union(generate.load_schema(path))
        )
        self.assertEqual(["media-buy/list-products-response.json"], matches)

    def test_get_reporting_status_and_list_account_changes_stay_as_they_are(self):
        for path in (
            "media-buy/get-reporting-status-response.json",
            "account/list-account-changes-response.json",
        ):
            with self.subTest(path=path):
                schema = generate.load_schema(path)
                self.assertIn("oneOf", schema)
                self.assertIsNone(generate.flat_required_union(schema))

        # Added to the tool list, each takes the path it always took: the
        # reporting status as a union with named variants, the account feed with
        # the error about untitled branches that carry properties.
        with mock.patch.object(generate, "TOOL_SCHEMAS", ["media-buy/get-reporting-status-response.json"]):
            generate._reset_will_generate_cache()
            kinds = {e["name"]: e["kind"] for e in generate.generated_schema_entries()
                     if e["name"] in ("GetReportingStatusResponse",)}
            self.assertEqual({"GetReportingStatusResponse": "union_interface"}, kinds)
        with mock.patch.object(generate, "TOOL_SCHEMAS", ["account/list-account-changes-response.json"]):
            generate._reset_will_generate_cache()
            with self.assertRaisesRegex(ValueError, "oneOf branch 0 must have a title"):
                list(generate.generated_schema_entries())

    def test_the_rule_still_holds_when_the_bundle_composes_the_envelope(self):
        # What 3.3.0-beta.3 does to list-products-response.json (adcp#8547).
        base = "https://adcontextprotocol.org/schemas/3.2.2/core/"
        composed = generate.load_schema("media-buy/list-products-response.json")
        composed = type(composed)(composed)
        composed["allOf"] = [{"$ref": base + "protocol-envelope.json"}]

        spec = generate.flat_required_union(composed)
        self.assertIsNotNone(spec)
        self.assertEqual("outcome", spec["discriminator"])
        flat = " ".join(generate.schema_to_struct("ListProductsResponse", composed).split())
        # status is required by the envelope, but 3.2.2 callers built this
        # response without it, so KEPT_FIELD_SHAPES keeps the tag omitempty.
        self.assertIn('Status TaskStatus `json:"status,omitempty"`', flat)
        self.assertIn('Outcome ListProductsResponseOutcome `json:"outcome"`', flat)
        self.assertIn('Products []CanonicalProduct `json:"products,omitzero"`', flat)
        self.assertIn(
            'appendUnsupportedIfSet(issues, "products", r.Products != nil)',
            generate.flat_union_methods("ListProductsResponse", composed, spec),
        )

    def test_a_bundle_that_adds_array_dependencies_still_matches(self):
        # 3.3.0-beta.3 adds `dependencies: {"collections": ["products"]}` to
        # list-products-response.json (and declares collections). The rule is
        # modelled, so the match holds and Validate carries it.
        composed = generate.load_schema("media-buy/list-products-response.json")
        composed = type(composed)(composed)
        composed["properties"] = type(composed["properties"])(composed["properties"])
        composed["properties"]["collections"] = {"type": "array", "items": {"type": "string"}}
        composed["dependencies"] = {"collections": ["products"]}

        spec = generate.flat_required_union(composed)
        self.assertIsNotNone(spec)
        self.assertEqual([{"key": "collections", "required": ["products"]}], spec["dependencies"])
        flat = " ".join(generate.schema_to_struct("ListProductsResponse", composed).split())
        # The bundle declares collections with the generated ResponseCollection
        # item type; the override above only has to be an array.
        self.assertIn('Collections []ResponseCollection `json:"collections,omitzero"`', flat)
        self.assertIn('Products []CanonicalProduct `json:"products,omitzero"`', flat)
        source = generate.flat_union_methods("ListProductsResponse", composed, spec)
        self.assertIn("if r.Collections != nil {", source)
        self.assertIn('if r.Products == nil && !reported("products") {', source)

        # The schema form is a rule it does not model, so that bump stops here.
        composed["dependencies"] = {"collections": {"required": ["products"]}}
        self.assertIsNone(generate.flat_required_union(composed))


BUNDLE_PRESENT = (Path(generate.__file__).parent / "media-buy" / "update-media-buy-request.json").exists()

# The nullable, non-required properties of the structs that only requests reach.
# Each one is in its struct's NullFields list; the Go field type is unchanged.
NULL_FIELDS_INVENTORY = {
    "UpdateMediaBuyRequest": ["DailyBudgetCap", "FrequencyCap", "BudgetCapTimezone", "Bidding"],
    "PackageUpdate": ["Budget", "MinSpendTarget", "Bidding", "DailyBudgetCap"],
    "ControlMediaBuyRequest": ["DailyBudgetCap", "FrequencyCap", "BudgetCapTimezone", "Bidding"],
    "PackageControl": ["Budget", "DailyBudgetCap", "MinSpendTarget", "Bidding"],
}


class NullBranchTest(unittest.TestCase):
    def test_the_shapes_that_accept_null(self):
        for name, prop in (
            ("type list", {"type": ["number", "null"]}),
            ("anyOf branch", {"anyOf": [{"type": "string"}, {"type": "null"}]}),
            ("oneOf branch", {"oneOf": [{"type": "object"}, {"const": None}]}),
            ("nested union", {"anyOf": [{"oneOf": [{"type": "integer"}, {"type": "null"}]}]}),
            ("enum value", {"enum": ["a", None]}),
            ("const", {"const": None}),
            ("single allOf", {"allOf": [{"type": ["string", "null"]}]}),
        ):
            with self.subTest(name):
                self.assertTrue(generate.schema_has_null_branch(prop))

    def test_the_shapes_that_do_not(self):
        for name, prop in (
            ("plain", {"type": "string"}),
            ("array", {"type": "array", "items": {"type": ["string", "null"]}}),
            ("object whose property is nullable", {"type": "object", "properties": {"a": {"type": ["string", "null"]}}}),
            ("enum", {"enum": ["a", "b"]}),
            ("union without null", {"anyOf": [{"type": "string"}, {"type": "integer"}]}),
            ("not a schema", True),
        ):
            with self.subTest(name):
                self.assertFalse(generate.schema_has_null_branch(prop))

    def test_a_ref_is_followed_and_a_cycle_stops(self):
        refs = {"nullable.json": {"type": ["string", "null"]}, "loop.json": {"$ref": "loop.json"}}
        with mock.patch.object(generate, "resolve_ref_schema", side_effect=refs.get):
            self.assertTrue(generate.schema_has_null_branch({"$ref": "nullable.json"}))
            self.assertFalse(generate.schema_has_null_branch({"$ref": "loop.json"}))


class NullFieldsGenerationTest(unittest.TestCase):
    SCHEMA = {
        "type": "object",
        "properties": OrderedDict([
            ("name", {"type": "string"}),
            ("cap", {"type": ["number", "null"], "description": "Daily cap. Null removes it."}),
            ("window", {"type": ["integer", "null"]}),
            ("needed", {"type": ["string", "null"]}),
            ("plain", {"type": "string"}),
        ]),
        "required": ["name", "needed"],
    }

    def generate(self, request_only=("Holder",)):
        with mock.patch.object(generate, "request_only_struct_names", return_value=frozenset(request_only)):
            return generate.schema_to_struct("Holder", self.SCHEMA)

    def test_a_request_only_struct_gets_the_list_and_an_encode_only_method(self):
        got = self.generate()

        self.assertIn('\tNullFields []string `json:"-" adcp:"Cap,Window"`\n}\n', got)
        self.assertIn("func (s Holder) MarshalJSON() ([]byte, error) {", got)
        self.assertIn("\treturn marshalSendFields[Holder](noMethod(s))", got)
        self.assertNotIn("UnmarshalJSON", got, "the lists are for sending; decoding stays as encoding/json does it")

    def test_the_list_names_only_optional_fields_whose_schema_accepts_null(self):
        got = self.generate()

        tag = re.search(r'adcp:"([^"]*)"', got).group(1).split(",")
        self.assertEqual(["Cap", "Window"], tag)  # not Name, Needed (required) or Plain

    def test_the_field_types_do_not_change(self):
        with_list = self.generate()
        without = self.generate(request_only=())

        self.assertNotIn("NullFields", without)
        self.assertNotIn("MarshalJSON", without)
        fields = lambda src: [line for line in src.splitlines() if line.startswith("\t") and "json:" in line and "NullFields" not in line]
        self.assertEqual(fields(without), fields(with_list))

    def test_a_struct_a_response_shares_is_left_alone(self):
        # request_only_struct_names is requested minus answered.
        with mock.patch.object(generate, "request_reach", return_value=(frozenset({"Holder"}), frozenset({"Holder"}))):
            got = generate.schema_to_struct("Holder", self.SCHEMA)
        self.assertNotIn("NullFields", got)

    def test_an_optional_field_is_not_listed(self):
        with mock.patch.object(generate, "request_only_struct_names", return_value=frozenset({"Holder"})):
            self.assertFalse(generate.accepts_null_field(
                "Holder", "cap", self.SCHEMA["properties"]["cap"], {"name"}, "Optional[float64]",
            ))
            self.assertTrue(generate.accepts_null_field(
                "Holder", "cap", self.SCHEMA["properties"]["cap"], {"name"}, "*float64",
            ))
            self.assertFalse(generate.accepts_null_field(
                "Holder", "needed", self.SCHEMA["properties"]["needed"], {"needed"}, "*string",
            ))
            self.assertFalse(generate.accepts_null_field(
                "Holder", "plain", self.SCHEMA["properties"]["plain"], set(), "string",
            ))

    def test_the_doc_comment_is_wrapped_and_names_a_field_of_the_list(self):
        got = self.generate()

        comment = got.split("\n\tNullFields")[0].rsplit("\n}", 1)[0]
        lines = [l for l in comment.splitlines() if l.startswith("\t// NullFields") or l.startswith("\t// ")]
        self.assertTrue(lines)
        self.assertTrue(all(len(l.expandtabs(4)) <= 84 for l in lines), lines)
        flat = " ".join(line.strip().removeprefix("//").strip() for line in got.splitlines())
        self.assertIn('(e.g. "Cap")', flat)
        self.assertIn("It is an error if a field in this list has a non-empty value", flat)

    def test_the_generated_source_is_valid_go_layout(self):
        got = self.generate()

        self.assertEqual(got.count("{"), got.count("}"))
        self.assertTrue(got.endswith("}\n"))

    @unittest.skipUnless(BUNDLE_PRESENT, "schema bundle has not been downloaded")
    def test_the_real_bundle_gives_the_four_request_structs_their_lists(self):
        self.assertEqual(
            {"ControlMediaBuyRequest", "PackageControl", "PackageUpdate", "UpdateMediaBuyRequest"},
            generate.request_only_struct_names() & set(NULL_FIELDS_INVENTORY),
        )
        found = {}
        for entry in generate.generated_schema_entries():
            if entry["kind"] != "struct":
                continue
            schema = entry["schema_obj"]
            required = generate.schema_required_names(schema)
            for json_name, prop in generate.schema_properties(schema).items():
                if not isinstance(prop, dict):
                    continue
                go_type, _ = generate.field_go_type_info(entry["name"], json_name, prop, required)
                if generate.accepts_null_field(entry["name"], json_name, prop, required, go_type):
                    found.setdefault(entry["name"], []).append(generate.pascal_case(json_name))
        self.assertEqual(NULL_FIELDS_INVENTORY, found)
        self.assertEqual(16, sum(len(v) for v in found.values()))

    @unittest.skipUnless(BUNDLE_PRESENT, "schema bundle has not been downloaded")
    def test_a_shared_struct_is_not_request_only(self):
        requested, answered = generate.request_reach()

        for name in ("WebhookActivityRecord", "ForecastPointDimension"):
            with self.subTest(name):
                self.assertIn(name, requested)
                self.assertIn(name, answered)
                self.assertNotIn(name, generate.request_only_struct_names())


class RequestReachTest(unittest.TestCase):
    """The walk behind request_only_struct_names, on a fake bundle."""

    SCHEMAS = {
        "tools/make-request.json": {"properties": {"item": {"$ref": "core/item.json"}, "loose": {"$ref": "core/both.json"}}},
        "tools/make-response.json": {"properties": {"echo": {"$ref": "core/both.json"}}},
        "core/item.json": {"properties": {"part": {"$ref": "core/part.json"}}},
        "core/part.json": {"type": "object"},
        "core/both.json": {"type": "object"},
        "core/unreached.json": {"type": "object"},
    }

    HINTS = {}

    def reach(self):
        specs = {
            "MakeRequest": {"tools/make-request.json"}, "MakeResponse": {"tools/make-response.json"},
            "Item": {"core/item.json"}, "Part": {"core/part.json"}, "Both": {"core/both.json"},
            "Unreached": {"core/unreached.json"},
        }
        with (
            mock.patch.object(generate, "schema_exists", side_effect=lambda rel: rel in self.SCHEMAS),
            mock.patch.object(generate, "load_schema_spec", side_effect=lambda spec: self.SCHEMAS[spec.split("#", 1)[0]]),
            mock.patch.object(generate, "ref_to_schema_path", side_effect=lambda ref: ref),
            mock.patch.object(generate, "TOOL_SCHEMAS", ["tools/make-request.json", "tools/make-response.json"]),
            mock.patch.object(generate, "WEBHOOK_SCHEMAS", []),
            mock.patch.object(generate, "_specs_by_struct_name", return_value=specs),
            mock.patch.object(generate, "INLINE_TYPE_HINTS", self.HINTS),
            mock.patch.object(generate, "_REQUEST_REACH_CACHE", None),
        ):
            return generate.request_reach(), generate.request_only_struct_names()

    def test_requested_answered_and_request_only(self):
        (requested, answered), only = self.reach()

        self.assertEqual({"MakeRequest", "Item", "Part", "Both"}, set(requested))
        self.assertEqual({"MakeResponse", "Both"}, set(answered))
        self.assertEqual({"MakeRequest", "Item", "Part"}, set(only))

    def test_a_type_hint_on_a_reached_struct_reaches_the_struct_it_names(self):
        # INLINE_TYPE_HINTS reuses a Go type for a field whose own schema pointer
        # does not show it; the reused struct is reached with the hinted one.
        self.HINTS = {("Item", "part"): "[]Unreached"}
        try:
            (requested, answered), only = self.reach()
        finally:
            self.HINTS = {}

        self.assertIn("Unreached", requested)
        self.assertIn("Unreached", only)
        self.assertNotIn("Unreached", answered)

    def test_a_type_hint_on_a_struct_nothing_reaches_adds_nothing(self):
        self.HINTS = {("Unreached", "x"): "[]Part", ("Nope", "y"): "[]Unreached"}
        try:
            (requested, _), _ = self.reach()
        finally:
            self.HINTS = {}

        self.assertNotIn("Unreached", requested)

    def test_a_node_inside_a_reached_schema_is_reached(self):
        self.assertTrue(generate._spec_is_covered({"a.json#/properties/x"}, "a.json#/properties/x/items"))
        self.assertTrue(generate._spec_is_covered({"a.json"}, "a.json#/properties/x"))
        self.assertFalse(generate._spec_is_covered({"a.json#/properties/y"}, "a.json#/properties/x"))
        self.assertFalse(generate._spec_is_covered({"b.json"}, "a.json"))


class NewSchemaShapeRulesTest(unittest.TestCase):
    """How the generator shapes what AdCP 3.3 adds, so that callers of 3.2 keep
    compiling and keep their bytes."""

    def test_a_new_optional_number_that_may_be_zero_is_a_pointer(self):
        for prop in ({"type": "integer"}, {"type": "number", "minimum": 0}, {"type": "integer", "minimum": -1}):
            go_type, _ = generate.field_go_type_info("BrandNewType", "count", prop, set())
            self.assertTrue(go_type.startswith("*"), prop)

    def test_a_number_that_cannot_be_zero_or_is_required_stays_a_value(self):
        cases = (
            ({"type": "integer", "minimum": 1}, set()),
            ({"type": "number", "exclusiveMinimum": 0}, set()),
            ({"type": "integer", "const": 3}, set()),
            ({"type": "integer", "enum": [1, 2]}, set()),
            ({"type": "integer"}, {"count"}),
        )
        for prop, required in cases:
            go_type, _ = generate.field_go_type_info("BrandNewType", "count", prop, required)
            self.assertIn(go_type, ("int", "float64"), prop)

    def test_a_number_the_previous_release_generated_keeps_its_type(self):
        legacy = sorted(generate.legacy_value_numbers())
        self.assertGreater(len(legacy), 600)
        type_name, json_name = legacy[0]
        go_type, _ = generate.field_go_type_info(type_name, json_name, {"type": "number"}, set())
        self.assertEqual("float64", go_type)

    def test_every_frozen_number_is_still_a_value_field_of_the_generated_types(self):
        source = (Path(generate.SCRIPT_DIR).parent / "types_gen.go").read_text()
        for type_name, json_name in sorted(generate.legacy_value_numbers()):
            body = re.search(r"^type %s struct \{\n(.*?)^\}" % type_name, source, re.S | re.M)
            self.assertIsNotNone(body, f"{type_name} is no longer generated; drop its legacy_value_numbers.txt lines")
            self.assertRegex(
                body.group(1),
                r"\s(int|float64)\s+`json:\"%s[,\"]" % re.escape(json_name),
                f"{type_name}.{json_name} is not a value number any more; drop its line",
            )

    def test_the_frozen_list_is_sorted_and_has_no_duplicates(self):
        lines = (Path(generate.SCRIPT_DIR) / "legacy_value_numbers.txt").read_text().split()
        self.assertEqual(sorted(set(lines)), lines)

    def test_a_pointer_slice_field_is_a_pointer_to_the_slice(self):
        with mock.patch.object(generate, "POINTER_SLICE_FIELDS", {("Holder", "items"): "an empty list is not an absent one"}):
            go_type, _ = generate.field_go_type_info(
                "Holder", "items", {"type": "array", "items": {"type": "string"}}, set(),
            )
            self.assertEqual("*[]string", go_type)
            with self.assertRaises(ValueError):
                generate.field_go_type_info("Holder", "items", {"type": "string"}, set())

    def test_a_type_with_two_forms_writes_one_of_them(self):
        schema = {
            "type": "object",
            "required": ["days"],
            "properties": {
                "days": {"type": "array", "items": {"type": "string"}},
                "start_hour": {"type": "integer"},
                "end_hour": {"type": "integer"},
                "start_time": {"type": "string"},
                "end_time": {"type": "string"},
                "label": {"type": "string"},
            },
        }
        forms = {
            "Window": {
                "forms": (("hours", ("start_hour", "end_hour")), ("clock", ("start_time", "end_time"))),
                "reason": "two forms",
            },
        }
        legacy = frozenset({("Window", "start_hour"), ("Window", "end_hour")})
        with mock.patch.object(generate, "ALTERNATIVE_FORMS", forms), \
                mock.patch.object(generate, "legacy_value_numbers", return_value=legacy):
            got = generate.schema_to_struct("Window", schema)
        self.assertIn("func (v Window) MarshalJSON() ([]byte, error)", got)
        self.assertIn("mutually exclusive", got)
        # Neither form is tagged as required, so tools/list does not ask for either.
        self.assertIn('`json:"start_hour,omitempty"`', got)
        self.assertIn('`json:"start_time,omitempty"`', got)
        # The first form is written with its fields present, hour 0 included.
        self.assertIn('StartHour int `json:"start_hour"`', re.sub(r"\s+", " ", got))

    def test_daypart_target_is_registered_as_two_forms(self):
        spec = generate.ALTERNATIVE_FORMS["DaypartTarget"]
        self.assertEqual(
            (("hours", ("start_hour", "end_hour")), ("clock", ("start_time", "end_time"))),
            tuple(spec["forms"]),
        )
        self.assertNotIn(("DaypartTarget", "start_hour"), generate.KEPT_FIELD_SHAPES)

    def test_refinement_result_has_its_own_installment_change_item(self):
        self.assertEqual(
            "RefinementUnsatisfiedInstallmentChange",
            generate.INLINE_TYPE_HINTS[("RefinementResult", "unsatisfied_installment_changes")],
        )
        self.assertIn("RefinementUnsatisfiedInstallmentChange", generate.INLINE_SCHEMA_TYPES)


if __name__ == "__main__":
    unittest.main()
