package adcp

import (
	"encoding/json"
	"reflect"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

const cancellationFeeSchema = "core/cancellation-policy.json#/properties/cancellation_fee"

// The schema requires rate for percent_remaining and amount for fixed_fee, and
// both accept 0 (minimum 0). omitempty dropped a 0, so the fee failed its own
// schema. Each row is the exact JSON the fee encodes to.
func TestCancellationFeeEncoding(t *testing.T) {
	for _, tc := range []struct {
		name string
		fee  CancellationFee
		want string
	}{
		{"percent_remaining rate 0 is sent", CancellationFee{Type: "percent_remaining"}, `{"type":"percent_remaining","rate":0}`},
		{"percent_remaining rate 0.25", CancellationFee{Type: "percent_remaining", Rate: 0.25}, `{"type":"percent_remaining","rate":0.25}`},
		{"percent_remaining rate 1", CancellationFee{Type: "percent_remaining", Rate: 1}, `{"type":"percent_remaining","rate":1}`},
		{"percent_remaining keeps a non-zero amount", CancellationFee{Type: "percent_remaining", Rate: 0.5, Amount: 10}, `{"type":"percent_remaining","rate":0.5,"amount":10}`},
		{"percent_remaining omits a zero amount", CancellationFee{Type: "percent_remaining", Rate: 0, Amount: 0}, `{"type":"percent_remaining","rate":0}`},
		{"fixed_fee amount 0 is sent", CancellationFee{Type: "fixed_fee"}, `{"type":"fixed_fee","amount":0}`},
		{"fixed_fee amount 250.5", CancellationFee{Type: "fixed_fee", Amount: 250.5}, `{"type":"fixed_fee","amount":250.5}`},
		{"fixed_fee keeps a non-zero rate", CancellationFee{Type: "fixed_fee", Rate: 0.1, Amount: 0}, `{"type":"fixed_fee","rate":0.1,"amount":0}`},
		{"fixed_fee omits a zero rate", CancellationFee{Type: "fixed_fee", Amount: 5}, `{"type":"fixed_fee","amount":5}`},
		{"full_commitment is unchanged", CancellationFee{Type: "full_commitment"}, `{"type":"full_commitment"}`},
		{"full_commitment keeps non-zero values", CancellationFee{Type: "full_commitment", Rate: 0.3, Amount: 4}, `{"type":"full_commitment","rate":0.3,"amount":4}`},
		{"none is unchanged", CancellationFee{Type: "none"}, `{"type":"none"}`},
		{"an unknown type is unchanged", CancellationFee{Type: "future_type"}, `{"type":"future_type"}`},
		{"an empty type is unchanged", CancellationFee{}, `{"type":""}`},
	} {
		t.Run(tc.name, func(t *testing.T) {
			got, err := json.Marshal(tc.fee)
			require.NoError(t, err)
			assert.Equal(t, tc.want, string(got))

			ptr, err := json.Marshal(&tc.fee)
			require.NoError(t, err)
			assert.Equal(t, tc.want, string(ptr), "a pointer encodes as the value does")
		})
	}
}

// A fee reaches the wire inside a CancellationPolicy, by value in the struct
// and through a pointer on a Product, so both paths keep the zero.
func TestCancellationFeeEncodingInsideItsParents(t *testing.T) {
	policy := CancellationPolicy{
		NoticePeriod:    Duration{Interval: 24, Unit: "hours"},
		CancellationFee: CancellationFee{Type: "fixed_fee"},
	}
	got, err := json.Marshal(policy)
	require.NoError(t, err)
	assert.JSONEq(t, `{"notice_period":{"interval":24,"unit":"hours"},"cancellation_fee":{"type":"fixed_fee","amount":0}}`, string(got))

	got, err = json.Marshal(&policy)
	require.NoError(t, err)
	assert.Contains(t, string(got), `"cancellation_fee":{"type":"fixed_fee","amount":0}`)
}

// The fee round-trips for every type value: the decoded value encodes to the
// JSON it was read from, and decoding is the standard one (no UnmarshalJSON).
func TestCancellationFeeRoundTrip(t *testing.T) {
	for _, raw := range []string{
		`{"type":"percent_remaining","rate":0}`,
		`{"type":"percent_remaining","rate":0.5}`,
		`{"type":"fixed_fee","amount":0}`,
		`{"type":"fixed_fee","amount":12.5}`,
		`{"type":"full_commitment"}`,
		`{"type":"none"}`,
	} {
		t.Run(raw, func(t *testing.T) {
			var fee CancellationFee
			require.NoError(t, json.Unmarshal([]byte(raw), &fee))
			out, err := json.Marshal(fee)
			require.NoError(t, err)
			assert.Equal(t, raw, string(out))
		})
	}
}

// The fixture the schema rejected before: with the zero sent, each fee type's
// encoding validates against the bundle's cancellation_fee schema.
func TestCancellationFeeZeroValidatesAgainstTheSchema(t *testing.T) {
	for _, tc := range []struct {
		name string
		fee  CancellationFee
	}{
		{"fixed_fee amount 0", CancellationFee{Type: "fixed_fee", Amount: 0}},
		{"percent_remaining rate 0", CancellationFee{Type: "percent_remaining", Rate: 0}},
		{"fixed_fee amount 100", CancellationFee{Type: "fixed_fee", Amount: 100}},
		{"percent_remaining rate 0.25", CancellationFee{Type: "percent_remaining", Rate: 0.25}},
		{"full_commitment", CancellationFee{Type: "full_commitment"}},
		{"none", CancellationFee{Type: "none"}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			assertEncodingSchemaValid(t, cancellationFeeSchema, tc.fee)
		})
	}
}

// The whole policy, as a product carries it, validates with a zero fee.
func TestCancellationPolicyWithAZeroFeeValidatesAgainstTheSchema(t *testing.T) {
	for _, fee := range []CancellationFee{
		{Type: "fixed_fee"},
		{Type: "percent_remaining"},
	} {
		t.Run(fee.Type, func(t *testing.T) {
			assertEncodingSchemaValid(t, "core/cancellation-policy.json", CancellationPolicy{
				NoticePeriod:    Duration{Interval: 48, Unit: "hours"},
				CancellationFee: fee,
			})
		})
	}
}

// MarshalJSON lists CancellationFee's fields by hand for the two fee types it
// handles, so a field added to the struct would be dropped for those types.
// This fails first, so the new field is added there too.
func TestCancellationFeeMarshalJSONListsEveryField(t *testing.T) {
	var names []string
	ft := reflect.TypeOf(CancellationFee{})
	for i := 0; i < ft.NumField(); i++ {
		names = append(names, ft.Field(i).Name)
	}
	assert.Equal(t, []string{"Type", "Rate", "Amount"}, names,
		"CancellationFee gained or lost a field: update the per-type structs in its MarshalJSON")
}
