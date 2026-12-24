package adcp

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strconv"
	"strings"
	"sync"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

// Round trip of schema-valid payloads through every generated type.
//
// testdata/roundtrip/cases.json holds, for every generated struct, payloads that
// validate against the bundle and together carry every property the schema
// declares (schemas/roundtrip_fixtures.py writes it from the bundle). The test
// checks each payload against the bundle again, decodes it into the Go type,
// encodes the value, and fails when a property of the payload is missing from
// the output (the type dropped something a peer sent) or the output carries a
// property the payload did not have (the type invented something).
//
// A difference that is known and kept is listed in roundTripKnownDifferences
// with its reason. An entry that no payload produces any more fails the test,
// so a fixed type takes its line out of the list. schemas/lint.py fails when
// cases.json no longer covers a property of the pinned bundle, so a bump that
// adds a property adds a case for it before the test runs.

type roundTripFile struct {
	Bundle string                   `json:"bundle"`
	Types  map[string]roundTripType `json:"types"`
}

type roundTripType struct {
	Schema      string            `json:"schema"`
	Cases       []roundTripCase   `json:"cases"`
	Unreachable map[string]string `json:"unreachable"`
}

type roundTripCase struct {
	Payload json.RawMessage `json:"payload"`
}

// roundTripKnownDifferences maps "Type lost|invented path" (or "Type decode
// path") to the reason the difference stays. Paths use [] for every array index
// and . between names. Three kinds of difference are explained by rule instead
// of by entry: a zero that a legacy number's omitempty drops or its missing
// omitempty writes (legacyZeroDifference), and an empty object or list that an
// omitempty map, slice or any field leaves out (emptyContainerDifference).
// Reasons shared by the known differences below. Every one is the behavior of
// the AdCP 3.2.2 types, which this bundle bump keeps so that callers keep
// compiling and keep their bytes.
const (
	whyNoField = "no Go field: a hand-written type that has never had one for the property, " +
		"a gap schemas/lint.py records (KNOWN_SCHEMA_GAPS, ALLOF_REF_EXTENSION_EXCEPTIONS)"
	whyNullAny = "an any field with omitempty cannot send null, which the schema gives a meaning " +
		"(it clears the value); changing the field type would break callers"
	whySpend      = "DeliveryTotals.MarshalJSON always writes spend, which the schema leaves optional"
	whyProvenance = "the Go type is core/provenance.json's, whose items require the field and " +
		"carry no omitempty; the payload reaches it through a path whose schema does not require it"
	whyAlwaysWritten = "a hand-written Go field without omitempty, written whenever its struct is present; " +
		"the schema leaves it optional"
	whyNumberAsInt = "the schema says number and the Go field is an int"
)

var roundTripKnownDifferences = map[string]string{
	"AudienceEvidenceRequirements invented accepted_attestation_issuers[].brand.brand_kit_override.logo.provenance.embedded_provenance[].method":   whyProvenance,
	"AudienceEvidenceRequirements invented accepted_attestation_issuers[].brand.brand_kit_override.logo.provenance.embedded_provenance[].provider": whyProvenance,
	"AudienceEvidenceRequirements invented accepted_attestation_issuers[].brand.brand_kit_override.logo.provenance.verification[].result":          whyProvenance,
	"AudienceEvidenceRequirements invented accepted_attestation_issuers[].brand.brand_kit_override.logo.provenance.verification[].verified_by":     whyProvenance,
	"AudienceEvidenceRequirements invented accepted_attestation_issuers[].brand.brand_kit_override.logo.provenance.watermarks[].media_type":        whyProvenance,
	"AudienceEvidenceRequirements invented accepted_attestation_issuers[].brand.brand_kit_override.logo.provenance.watermarks[].provider":          whyProvenance,
	"ControlMediaBuyRequest lost bidding":         whyNullAny,
	"ControlMediaBuyRequest lost frequency_cap":   whyNullAny,
	"CreativeFormat lost assets[].asset_group_id": whyNoField,
	"CreativeFormat lost assets[].asset_role":     whyNoField,
	"CreativeFormat lost assets[].overlays":       whyNoField,
	"CreativeFormat lost assets[].requirements":   whyNoField,
	"CreativeFormat lost renders[].dimensions":    whyNoField,
	"CreativeFormat lost renders[].role":          whyNoField,
	"DeliveryTotals invented spend":               whySpend,
	"DeliveryWindow invented totals.spend":        whySpend,
	"Destination invented delivery_method.vendor.brand_kit_override.logo.provenance.disclosure.jurisdictions[].country":           whyProvenance,
	"Destination invented delivery_method.vendor.brand_kit_override.logo.provenance.disclosure.jurisdictions[].regulation":        whyProvenance,
	"Destination invented delivery_method.vendor.brand_kit_override.logo.provenance.embedded_provenance[].verify_agent.agent_url": whyProvenance,
	"Destination invented delivery_method.vendor.brand_kit_override.logo.provenance.watermarks[].verify_agent.agent_url":          whyProvenance,
	"GetMediaBuyDeliveryResponse invented attribution_window.model":                                                               whyAlwaysWritten,
	"GetSignalsResponseSignal decode deployments.estimated_activation_duration_minutes":                                           whyNumberAsInt,
	"ListCreativesRequest lost filters.accounts":                                                                                  whyNoField,
	"ListCreativesRequest lost filters.asset_types":                                                                               whyNoField,
	"ListCreativesRequest lost filters.assigned_to_packages":                                                                      whyNoField,
	"ListCreativesRequest lost filters.concept_ids":                                                                               whyNoField,
	"ListCreativesRequest lost filters.created_after":                                                                             whyNoField,
	"ListCreativesRequest lost filters.created_before":                                                                            whyNoField,
	"ListCreativesRequest lost filters.ext":                                                                                       whyNoField,
	"ListCreativesRequest lost filters.format_kinds":                                                                              whyNoField,
	"ListCreativesRequest lost filters.has_served":                                                                                whyNoField,
	"ListCreativesRequest lost filters.has_variables":                                                                             whyNoField,
	"ListCreativesRequest lost filters.indicator_types":                                                                           whyNoField,
	"ListCreativesRequest lost filters.media_buy_ids":                                                                             whyNoField,
	"ListCreativesRequest lost filters.name_contains":                                                                             whyNoField,
	"ListCreativesRequest lost filters.statuses":                                                                                  whyNoField,
	"ListCreativesRequest lost filters.tags":                                                                                      whyNoField,
	"ListCreativesRequest lost filters.tags_any":                                                                                  whyNoField,
	"ListCreativesRequest lost filters.unassigned":                                                                                whyNoField,
	"ListCreativesRequest lost filters.updated_after":                                                                             whyNoField,
	"ListCreativesRequest lost filters.updated_before":                                                                            whyNoField,
	"MediaBuyDelivery invented windows[].totals.spend":                                                                            whySpend,
	"PackageControl lost bidding":                                                                                                 whyNullAny,
	"PackageUpdate lost bidding":                                                                                                  whyNullAny,
	"ProductFilters lost signal_targeting[].targeting_mode":                                                                       whyNoField,
	"SyncCatalogsRequest invented catalogs[].catalog_id":                                                                          whyAlwaysWritten,
	"SyncCatalogsRequest lost catalogs[].type":                                                                                    whyNoField,
	"SyncEventSourcesRequest lost event_sources[].action_source":                                                                  whyNoField,
	"SyncEventSourcesRequest lost event_sources[].allowed_domains":                                                                whyNoField,
	"SyncEventSourcesRequest lost event_sources[].event_types":                                                                    whyNoField,
	"SyncEventSourcesRequest lost event_sources[].name":                                                                           whyNoField,
	"SyncEventSourcesRequest lost event_sources[].surface":                                                                        whyNoField,
	"SyncEventSourcesRequest lost event_sources[].value_currencies":                                                               whyNoField,
	"SyncPlansRequest invented plans[].approved_sellers":                                                                          whyAlwaysWritten,
	"SyncReportingReceiptsRequest lost receipts[].observed_control_totals":                                                        whyNoField,
	"UpdateMediaBuyRequest lost frequency_cap":                                                                                    whyNullAny,
}

func loadRoundTripCases(t testing.TB) roundTripFile {
	t.Helper()
	raw, err := os.ReadFile(filepath.Join("testdata", "roundtrip", "cases.json"))
	require.NoError(t, err)
	var f roundTripFile
	require.NoError(t, json.Unmarshal(raw, &f))
	return f
}

// roundTripDifference is one property that differs between the payload and the
// value encoded from it. Only the outermost path of a missing or added subtree
// is reported.
type roundTripDifference struct {
	kind string // "lost" or "invented"
	path string // names joined by ".", array levels written "[]"
	want any    // the payload's value; nil when invented
	got  any    // the encoded value; nil when lost
}

func (d roundTripDifference) String() string { return d.kind + " " + d.path }

func roundTripDifferences(payload, encoded any) []roundTripDifference {
	var out []roundTripDifference
	var walk func(path string, want, got any)
	join := func(path, name string) string {
		if path == "" {
			return name
		}
		return path + "." + name
	}
	walk = func(path string, want, got any) {
		switch w := want.(type) {
		case map[string]any:
			g, ok := got.(map[string]any)
			if !ok {
				out = append(out, roundTripDifference{"lost", path, want, got})
				return
			}
			for k, wv := range w {
				gv, present := g[k]
				if !present {
					out = append(out, roundTripDifference{"lost", join(path, k), wv, nil})
					continue
				}
				walk(join(path, k), wv, gv)
			}
			for k, gv := range g {
				if _, present := w[k]; !present {
					out = append(out, roundTripDifference{"invented", join(path, k), nil, gv})
				}
			}
		case []any:
			g, ok := got.([]any)
			if !ok || len(g) != len(w) {
				out = append(out, roundTripDifference{"lost", path + "[]", want, got})
				return
			}
			for i := range w {
				walk(path+"[]", w[i], g[i])
			}
		default:
			if !roundTripScalarEqual(want, got) {
				out = append(out, roundTripDifference{"lost", path, want, got})
			}
		}
	}
	walk("", payload, encoded)
	sort.Slice(out, func(i, j int) bool { return out[i].String() < out[j].String() })
	return out
}

// legacyNumbers lists the optional numbers that adcp/v3 generated as plain values
// before AdCP 3.3 (schemas/legacy_value_numbers.txt). Callers use them, so their
// type stays; every optional number added since is a pointer when the schema
// allows 0.
var legacyNumbers = sync.OnceValue(func() map[string]bool {
	raw, err := os.ReadFile(filepath.Join(schemaBundleDir, "legacy_value_numbers.txt"))
	if err != nil {
		panic(err)
	}
	out := map[string]bool{}
	for _, line := range strings.Fields(string(raw)) {
		out[line] = true
	}
	return out
})

// legacyZeroDifference reports whether diff is the known behavior of such a
// number, or of an optional number on a hand-written struct (lint.py holds
// those to the pointer rule through its optional_numeric_pointer check): a zero that its omitempty tag drops, or a zero that its missing
// omitempty writes although the payload had no such property.
func legacyZeroDifference(root reflect.Type, diff roundTripDifference) bool {
	owner, field, ok := goFieldAt(root, diff.path)
	if !ok {
		return false
	}
	_, generated := generatedRoundTripTypes[owner.Name()]
	if generated && !legacyNumbers()[owner.Name()+"."+jsonName(field)] {
		return false
	}
	switch field.Type.Kind() {
	case reflect.Int, reflect.Int64, reflect.Float64:
	default:
		return false
	}
	omits := strings.Contains(field.Tag.Get("json"), "omitempty") || strings.Contains(field.Tag.Get("json"), "omitzero")
	switch diff.kind {
	case "lost":
		return omits && isZeroNumber(diff.want)
	case "invented":
		return !omits && isZeroNumber(diff.got)
	}
	return false
}

// emptyContainerDifference reports whether diff is an empty object or list that
// the omitempty tag of a map, slice or any field leaves out. Every optional
// container of these types is written that way.
func emptyContainerDifference(root reflect.Type, diff roundTripDifference) bool {
	if diff.kind != "lost" {
		return false
	}
	switch w := diff.want.(type) {
	case map[string]any:
		if len(w) != 0 {
			return false
		}
	case []any:
		if len(w) != 0 {
			return false
		}
	default:
		return false
	}
	_, field, ok := goFieldAt(root, diff.path)
	if !ok || !strings.Contains(field.Tag.Get("json"), "omitempty") {
		return false
	}
	switch field.Type.Kind() {
	case reflect.Map, reflect.Slice, reflect.Interface:
		return true
	}
	return false
}

// decodeErrorPath is the path of the value that could not be decoded, without
// the array indexes that Go 1.27 adds to it and earlier releases leave out.
func decodeErrorPath(err *json.UnmarshalTypeError) string {
	var names []string
	for _, part := range strings.Split(err.Field, ".") {
		if _, err := strconv.Atoi(part); err != nil {
			names = append(names, part)
		}
	}
	return strings.Join(names, ".")
}

func isZeroNumber(v any) bool {
	n, ok := v.(json.Number)
	if !ok {
		return false
	}
	f, err := n.Float64()
	return err == nil && f == 0
}

func jsonName(f reflect.StructField) string {
	name, _, _ := strings.Cut(f.Tag.Get("json"), ",")
	return name
}

// goFieldAt resolves a difference path to the struct field it names and the
// struct that holds it. It reports false where the path leaves typed Go
// values (an any, a raw message) or names no field.
func goFieldAt(t reflect.Type, path string) (reflect.Type, reflect.StructField, bool) {
	var owner reflect.Type
	var field reflect.StructField
	found := false
	for _, segment := range strings.Split(path, ".") {
		levels := strings.Count(segment, "[]")
		name := strings.TrimSuffix(segment, strings.Repeat("[]", levels))
		for t.Kind() == reflect.Pointer {
			t = t.Elem()
		}
		switch t.Kind() {
		case reflect.Map:
			t = t.Elem() // the segment is a map key
			found = false
			continue
		case reflect.Struct:
		default:
			return nil, field, false
		}
		f, ok := structFieldByJSONName(t, name)
		if !ok {
			return nil, field, false
		}
		owner, field, found = t, f, true
		t = f.Type
		for i := 0; i < levels; i++ {
			for t.Kind() == reflect.Pointer {
				t = t.Elem()
			}
			if t.Kind() != reflect.Slice && t.Kind() != reflect.Array {
				return nil, field, false
			}
			t = t.Elem()
		}
	}
	return owner, field, found
}

func structFieldByJSONName(t reflect.Type, name string) (reflect.StructField, bool) {
	for i := 0; i < t.NumField(); i++ {
		f := t.Field(i)
		tag := jsonName(f)
		if tag == name && tag != "" {
			return f, true
		}
		if f.Anonymous && tag == "" {
			ft := f.Type
			for ft.Kind() == reflect.Pointer {
				ft = ft.Elem()
			}
			if ft.Kind() == reflect.Struct {
				if got, ok := structFieldByJSONName(ft, name); ok {
					return got, true
				}
			}
		}
	}
	return reflect.StructField{}, false
}

func roundTripScalarEqual(a, b any) bool {
	an, aok := a.(json.Number)
	bn, bok := b.(json.Number)
	if aok && bok {
		af, aerr := an.Float64()
		bf, berr := bn.Float64()
		return aerr == nil && berr == nil && af == bf
	}
	return a == b
}

func decodeRoundTripTree(raw []byte) (any, error) {
	dec := json.NewDecoder(bytes.NewReader(raw))
	dec.UseNumber()
	var v any
	if err := dec.Decode(&v); err != nil {
		return nil, err
	}
	return v, nil
}

func TestGeneratedTypesRoundTripSchemaValidPayloads(t *testing.T) {
	requireSchemaBundle(t)
	f := loadRoundTripCases(t)
	version, err := os.ReadFile(filepath.Join(schemaBundleDir, "VERSION"))
	require.NoError(t, err)
	require.Equal(t, strings.TrimSpace(string(version)), f.Bundle,
		"testdata/roundtrip/cases.json is for another bundle; run schemas/roundtrip_fixtures.py")

	seen := map[string]bool{}
	names := make([]string, 0, len(generatedRoundTripTypes))
	for name := range generatedRoundTripTypes {
		names = append(names, name)
	}
	sort.Strings(names)
	for _, name := range names {
		entry := generatedRoundTripTypes[name]
		spec, ok := f.Types[name]
		if !ok {
			t.Errorf("%s has no round-trip cases; run schemas/roundtrip_fixtures.py", name)
			continue
		}
		if spec.Schema != entry.schema {
			t.Errorf("%s: cases are for schema %q, the type is generated from %q; run schemas/roundtrip_fixtures.py",
				name, spec.Schema, entry.schema)
			continue
		}
		for i, c := range spec.Cases {
			label := fmt.Sprintf("%s case %d", name, i)
			assertSchemaValid(t, spec.Schema, c.Payload)
			want, err := decodeRoundTripTree(c.Payload)
			require.NoError(t, err, label)
			value := entry.new()
			if err := json.Unmarshal(c.Payload, value); err != nil {
				var typeErr *json.UnmarshalTypeError
				if errors.As(err, &typeErr) {
					key := name + " decode " + decodeErrorPath(typeErr)
					if _, known := roundTripKnownDifferences[key]; known {
						seen[key] = true
						continue
					}
				}
				t.Errorf("%s: decode: %v", label, err)
				continue
			}
			encoded, err := json.Marshal(value)
			if err != nil {
				t.Errorf("%s: encode: %v", label, err)
				continue
			}
			got, err := decodeRoundTripTree(encoded)
			require.NoError(t, err, label)
			for _, diff := range roundTripDifferences(want, got) {
				if legacyZeroDifference(reflect.TypeOf(value), diff) || emptyContainerDifference(reflect.TypeOf(value), diff) {
					continue
				}
				key := name + " " + diff.String()
				if _, known := roundTripKnownDifferences[key]; known {
					seen[key] = true
					continue
				}
				t.Errorf("%s: %s\npayload: %s\nencoded: %s", label, diff, c.Payload, encoded)
			}
		}
	}
	for key, reason := range roundTripKnownDifferences {
		if !seen[key] {
			t.Errorf("stale known difference %q (%s): no payload produces it; delete the entry", key, reason)
		}
	}
}

// TestRoundTripDifferencesFindLossAndInvention keeps the comparison honest: a
// dropped property, an invented one and a changed scalar must each be reported.
func TestRoundTripDifferencesFindLossAndInvention(t *testing.T) {
	want := map[string]any{
		"a": json.Number("1"),
		"b": map[string]any{"c": "x", "d": []any{map[string]any{"e": true}}},
		"f": json.Number("0"),
	}
	got := map[string]any{
		"a": json.Number("1.0"),
		"b": map[string]any{"c": "y", "d": []any{map[string]any{}}, "z": true},
		"g": json.Number("0"),
	}
	var found []string
	for _, d := range roundTripDifferences(want, got) {
		found = append(found, d.String())
	}
	require.Equal(t, []string{
		"invented b.z",
		"invented g",
		"lost b.c",
		"lost b.d[].e",
		"lost f",
	}, found)
}

// A legacy number's zero is explained by rule; a number the pointer rule left a
// value (its schema cannot be 0) and a pointer number are not.
func TestLegacyZeroDifferenceRule(t *testing.T) {
	zero := json.Number("0")

	// DeliveryTotals.impressions was generated as a value number before 3.3.
	totals := reflect.TypeOf(DeliveryTotals{})
	assert.True(t, legacyZeroDifference(totals, roundTripDifference{"lost", "impressions", zero, nil}))
	assert.False(t, legacyZeroDifference(totals, roundTripDifference{"lost", "impressions", json.Number("5"), nil}), "only a zero")
	assert.False(t, legacyZeroDifference(totals, roundTripDifference{"invented", "impressions", nil, zero}), "omitempty does not invent")

	// A field the generator made a pointer in 3.3 keeps its zero, so a lost zero is a failure.
	point := reflect.TypeOf(LaterProposalsState{})
	assert.False(t, legacyZeroDifference(point, roundTripDifference{"lost", "created_count", zero, nil}))

	// A number with a lower bound of 1 is a value in 3.3 and is not in the legacy list.
	series := reflect.TypeOf(LimitedSeries{})
	assert.False(t, legacyZeroDifference(series, roundTripDifference{"lost", "total_installments", zero, nil}))
}

func TestEmptyContainerDifferenceRule(t *testing.T) {
	root := reflect.TypeOf(ArtifactMetadata{})
	assert.True(t, emptyContainerDifference(root, roundTripDifference{"lost", "open_graph", map[string]any{}, nil}))
	assert.False(t, emptyContainerDifference(root, roundTripDifference{"lost", "open_graph", map[string]any{"a": "b"}, nil}), "only an empty one")
	assert.False(t, emptyContainerDifference(root, roundTripDifference{"invented", "open_graph", nil, map[string]any{}}))

	// A pointer to a slice keeps an empty list.
	ids := reflect.TypeOf(ListAccountsRequest{})
	assert.False(t, emptyContainerDifference(ids, roundTripDifference{"lost", "request_ids", []any{}, nil}))
}
