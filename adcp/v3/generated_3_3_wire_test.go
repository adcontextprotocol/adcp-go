package adcp

import (
	"encoding/json"
	"reflect"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

// Wire behaviour the 3.3 bundle adds to the generated types: DaypartTarget's
// second form, a result entry that keeps its reason, optional numbers that keep
// zero, pointer-to-slice fields, and the audience caps a dataset-only seller
// can send.

const daypartSchema = "core/daypart-target.json"

func TestDaypartTargetClockFormRoundTrips(t *testing.T) {
	raw := []byte(`{"days":["monday"],"start_time":"19:30","end_time":"23:00","timezone":"inventory_local","label":"Prime"}`)
	assertSchemaValid(t, daypartSchema, raw)

	var d DaypartTarget
	require.NoError(t, json.Unmarshal(raw, &d))
	assert.Equal(t, "19:30", d.StartTime)
	assert.Equal(t, "23:00", d.EndTime)
	assert.Zero(t, d.StartHour)
	assert.Zero(t, d.EndHour)

	out, err := json.Marshal(d)
	require.NoError(t, err)
	assert.JSONEq(t, string(raw), string(out))
	assertSchemaValid(t, daypartSchema, out)
}

// The hours form is what 3.2 callers send. Its output stays byte for byte what
// it was when start_hour and end_hour were required, hour 0 included.
func TestDaypartTargetHoursFormKeepsItsBytes(t *testing.T) {
	cases := map[string]DaypartTarget{
		`{"days":["monday","tuesday"],"start_hour":6,"end_hour":10,"timezone":"inventory_local","label":"Morning"}`: {
			Days: []DayOfWeek{"monday", "tuesday"}, StartHour: 6, EndHour: 10, Timezone: "inventory_local", Label: "Morning",
		},
		`{"days":["sunday"],"start_hour":0,"end_hour":6}`: {
			Days: []DayOfWeek{"sunday"}, StartHour: 0, EndHour: 6,
		},
		`{"days":["sunday"],"start_hour":18,"end_hour":0}`: {
			Days: []DayOfWeek{"sunday"}, StartHour: 18,
		},
		`{"days":["sunday"],"start_hour":0,"end_hour":0}`: {
			Days: []DayOfWeek{"sunday"},
		},
	}
	for want, value := range cases {
		out, err := json.Marshal(value)
		require.NoError(t, err)
		assert.Equal(t, want, string(out))

		var back DaypartTarget
		require.NoError(t, json.Unmarshal([]byte(want), &back))
		assert.Equal(t, value, back)
	}
}

func TestDaypartTargetBothFormsIsAnError(t *testing.T) {
	_, err := json.Marshal(DaypartTarget{Days: []DayOfWeek{"monday"}, StartHour: 6, EndHour: 10, StartTime: "06:00", EndTime: "10:00"})
	require.Error(t, err)
	assert.Contains(t, err.Error(), "mutually exclusive")

	// One value of a form is enough to count as that form.
	_, err = json.Marshal(DaypartTarget{Days: []DayOfWeek{"monday"}, EndHour: 10, StartTime: "06:00"})
	require.Error(t, err)

	// The error surfaces when the value is nested.
	_, err = json.Marshal(Targeting{DaypartTargets: []DaypartTarget{{Days: []DayOfWeek{"monday"}, StartHour: 6, EndHour: 10, EndTime: "10:00"}}})
	require.Error(t, err)
}

func TestDaypartTargetsNestedInTargetingKeepBothForms(t *testing.T) {
	raw := []byte(`{"daypart_targets":[` +
		`{"days":["monday"],"start_hour":0,"end_hour":6},` +
		`{"days":["friday"],"start_time":"19:30","end_time":"23:00"}]}`)
	assertSchemaValid(t, "core/targeting.json", raw)

	var tg Targeting
	require.NoError(t, json.Unmarshal(raw, &tg))
	require.Len(t, tg.DaypartTargets, 2)
	assert.Equal(t, "19:30", tg.DaypartTargets[1].StartTime)

	out, err := json.Marshal(tg)
	require.NoError(t, err)
	assert.JSONEq(t, string(raw), string(out))
	assertSchemaValid(t, "core/targeting.json", out)
}

// tools/list infers its schema from struct tags, not from MarshalJSON, so a
// start_hour tag without omitempty would advertise hours as required and a
// client would reject the clock form before sending it.
func TestDaypartTargetToolSchemaRequiresOnlyDays(t *testing.T) {
	schema := permissiveSchemaFor[Targeting]()
	require.Contains(t, schema.Properties, "daypart_targets")
	items := schema.Properties["daypart_targets"].Items
	require.NotNil(t, items)
	assert.Equal(t, []string{"days"}, items.Required)
	for _, name := range []string{"start_hour", "end_hour", "start_time", "end_time"} {
		assert.Contains(t, items.Properties, name)
	}

	direct := permissiveSchemaFor[DaypartTarget]()
	assert.Equal(t, []string{"days"}, direct.Required)
}

func TestRefinementResultKeepsTheReasonOfEachUnsatisfiedInstallment(t *testing.T) {
	raw := []byte(`{"source_proposal_id":"p1","outcome":"unable","reason_code":"constraint_unsatisfiable","reason":"x",` +
		`"unsatisfied_installment_changes":[{"product_id":"prod","installment_ref":` +
		`{"collection_ref":{"publisher_domain":"example.com","collection_id":"c"},"installment_id":"i"},` +
		`"action":"include","reason":"sold to another buyer"}]}`)
	assertSchemaValid(t, "media-buy/refine-proposals-response.json#/properties/results/items", raw)

	var r RefinementResult
	require.NoError(t, json.Unmarshal(raw, &r))
	require.Len(t, r.UnsatisfiedInstallmentChanges, 1)
	assert.Equal(t, "sold to another buyer", r.UnsatisfiedInstallmentChanges[0].Reason)
	assert.Equal(t, "i", r.UnsatisfiedInstallmentChanges[0].InstallmentRef.InstallmentID)

	out, err := json.Marshal(r)
	require.NoError(t, err)
	assert.JSONEq(t, string(raw), string(out))
}

// An optional number that the schema lets be 0 is a pointer, so that 0 is sent
// and an unset field is not.
func TestNewOptionalNumbersKeepZero(t *testing.T) {
	cases := []struct {
		name string
		keys []string
		into any
	}{
		{"LaterProposalsState", []string{"created_count"}, &LaterProposalsState{}},
		{"DeliveryDOOHVenueBreakdown", []string{"plays"}, &DeliveryDOOHVenueBreakdown{}},
		{"DeliveryPrintMetrics", []string{"circulation_delivered"}, &DeliveryPrintMetrics{}},
		{"DeadlinePolicy", []string{"booking_lead_days", "cancellation_lead_days"}, &DeadlinePolicy{}},
		{"DeliveryProjection", []string{"projected_impressions", "projected_spend"}, &DeliveryProjection{}},
		{"ForecastPoint", []string{"audience_multiplier"}, &ForecastPoint{}},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			zero := map[string]any{}
			for _, k := range c.keys {
				zero[k] = 0
			}
			raw, err := json.Marshal(zero)
			require.NoError(t, err)
			require.NoError(t, json.Unmarshal(raw, c.into))
			out, err := json.Marshal(c.into)
			require.NoError(t, err)
			var sent map[string]any
			require.NoError(t, json.Unmarshal(out, &sent))
			for _, k := range c.keys {
				assert.EqualValues(t, 0, sent[k], k)
				assert.Contains(t, sent, k)
			}

			// Left unset, the same fields are not sent.
			empty, err := json.Marshal(reflect.New(reflect.TypeOf(c.into).Elem()).Interface())
			require.NoError(t, err)
			var unset map[string]any
			require.NoError(t, json.Unmarshal(empty, &unset))
			for _, k := range c.keys {
				assert.NotContains(t, unset, k)
			}
		})
	}
}

// The structs below were comparable before the field was added. A slice field
// would end that, so each holds a pointer to a slice.
func TestPointerSliceFieldsKeepStructsComparable(t *testing.T) {
	for _, v := range []any{
		ProductIdentity{}, ListAccountsRequest{}, CanonicalProposal{}, PackageCreativeApproval{},
	} {
		assert.True(t, reflect.TypeOf(v).Comparable(), "%T", v)
	}
	// A compile check as well as a reflect one.
	_ = map[PackageCreativeApproval]struct{}{}
	_ = map[ProductIdentity]struct{}{}
}

func TestPointerSliceFieldsRoundTrip(t *testing.T) {
	t.Run("ProductIdentity", func(t *testing.T) {
		raw := `{"persistent_identifier":true,"match_keys":[]}`
		var v ProductIdentity
		require.NoError(t, json.Unmarshal([]byte(raw), &v))
		require.NotNil(t, v.MatchKeys, "an empty list is not an absent one")
		out, err := json.Marshal(v)
		require.NoError(t, err)
		assert.JSONEq(t, raw, string(out))

		out, err = json.Marshal(ProductIdentity{PersistentIdentifier: true})
		require.NoError(t, err)
		assert.JSONEq(t, `{"persistent_identifier":true}`, string(out))
	})
	t.Run("ListAccountsRequest", func(t *testing.T) {
		var v ListAccountsRequest
		require.NoError(t, json.Unmarshal([]byte(`{"request_ids":["r1","r2"]}`), &v))
		require.NotNil(t, v.RequestIDs)
		assert.Equal(t, []string{"r1", "r2"}, *v.RequestIDs)
		out, err := json.Marshal(v)
		require.NoError(t, err)
		assert.Contains(t, string(out), `"request_ids":["r1","r2"]`)
		out, err = json.Marshal(ListAccountsRequest{})
		require.NoError(t, err)
		assert.NotContains(t, string(out), "request_ids")
	})
	t.Run("PackageCreativeApproval", func(t *testing.T) {
		raw := `{"creative_id":"c","approval_status":"approved",` +
			`"installment_refs":[{"collection_ref":{"publisher_domain":"example.com","collection_id":"c"},"installment_id":"i"}]}`
		var v PackageCreativeApproval
		require.NoError(t, json.Unmarshal([]byte(raw), &v))
		require.NotNil(t, v.InstallmentRefs)
		assert.Equal(t, "i", (*v.InstallmentRefs)[0].InstallmentID)
		out, err := json.Marshal(v)
		require.NoError(t, err)
		assert.JSONEq(t, raw, string(out))
	})
	t.Run("CanonicalProposal", func(t *testing.T) {
		var v CanonicalProposal
		require.NoError(t, json.Unmarshal([]byte(`{"proposal_id":"p","holds":[{"product_id":"prod",`+
			`"installment_ref":{"collection_ref":{"publisher_domain":"example.com","collection_id":"c"},"installment_id":"i"},"hold_rank":1}]}`), &v))
		require.NotNil(t, v.Holds)
		assert.Len(t, *v.Holds, 1)
		out, err := json.Marshal(v)
		require.NoError(t, err)
		assert.Contains(t, string(out), `"holds":[{`)
	})
}

// A pointer to an empty slice is sent as [], not left out: the schema allows an
// empty list on each of these fields, and an empty list says something an
// absent one does not.
func TestPointerSliceFieldsKeepAnEmptyList(t *testing.T) {
	t.Run("ListAccountsRequest.request_ids", func(t *testing.T) {
		var v ListAccountsRequest
		require.NoError(t, json.Unmarshal([]byte(`{"request_ids":[]}`), &v))
		require.NotNil(t, v.RequestIDs, "an empty list is not an absent one")
		assert.Empty(t, *v.RequestIDs)
		out, err := json.Marshal(v)
		require.NoError(t, err)
		assert.Contains(t, string(out), `"request_ids":[]`)
	})
	t.Run("CanonicalProposal.holds", func(t *testing.T) {
		var v CanonicalProposal
		require.NoError(t, json.Unmarshal([]byte(`{"proposal_id":"p","holds":[]}`), &v))
		require.NotNil(t, v.Holds, "an empty list is not an absent one")
		assert.Empty(t, *v.Holds)
		out, err := json.Marshal(v)
		require.NoError(t, err)
		assert.Contains(t, string(out), `"holds":[]`)
	})
	t.Run("PackageCreativeApproval.trackers and installment_refs", func(t *testing.T) {
		var v PackageCreativeApproval
		require.NoError(t, json.Unmarshal([]byte(
			`{"creative_id":"c","approval_status":"approved","trackers":[],"installment_refs":[]}`), &v))
		require.NotNil(t, v.Trackers, "an empty list is not an absent one")
		require.NotNil(t, v.InstallmentRefs, "an empty list is not an absent one")
		assert.Empty(t, *v.Trackers)
		assert.Empty(t, *v.InstallmentRefs)
		out, err := json.Marshal(v)
		require.NoError(t, err)
		assert.Contains(t, string(out), `"trackers":[]`)
		assert.Contains(t, string(out), `"installment_refs":[]`)
	})
}

// A seller that supports only dataset activation names no identifier types and
// no minimum audience size. 3.2.2 required both, with a lower bound of 1 each,
// so what is omitted now was never valid before: nothing that validated under
// 3.2.2 is encoded differently.
func TestAudienceTargetingCapsDatasetOnlySellerOmitsIdentifierFields(t *testing.T) {
	caps := AudienceTargetingCaps{SupportedActivationMethods: []string{"dataset"}}
	out, err := json.Marshal(caps)
	require.NoError(t, err)
	assert.JSONEq(t, `{"supported_activation_methods":["dataset"]}`, string(out))

	full := AudienceTargetingCaps{SupportedIdentifierTypes: []string{"hashed_email"}, MinimumAudienceSize: 1000}
	out, err = json.Marshal(full)
	require.NoError(t, err)
	assert.JSONEq(t, `{"supported_identifier_types":["hashed_email"],"minimum_audience_size":1000}`, string(out))
}
