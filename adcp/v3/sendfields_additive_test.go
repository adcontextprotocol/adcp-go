package adcp

import (
	"encoding/json"
	"reflect"
	"strings"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

// The lists are for sending. Decoding does not fill them and nothing about
// decoding changes: a caller's DisallowUnknownFields and UseNumber still apply
// inside these types, a decode into a value that was used before sets no list,
// and a decoded value is DeepEqual to the literal that built it. A receiver that
// must tell an explicit null from an absent key reads the raw JSON.

// bigNumber is not exactly a float64, so UseNumber and the float64 default tell
// apart.
const bigNumber = `12345678901234567890`

type additiveCase struct {
	name     string
	fresh    func() any    // a pointer to a zero value
	nested   func(any) any // a pointer to packages[0], or nil
	strict   bool          // decodes with its own options; Plan has an UnmarshalJSON of its own
	unknown  string        // a document with an unknown top-level key
	unknownN string        // the same, in packages[0]; "" where the type has none
	number   string        // a document with bigNumber in the any field that numberOf reads
	numberOf func(any) any
	null     string // a document with explicit nulls
	zero     string // a document with explicit false or 0
	literal  any    // what zero decodes to
}

var additiveCases = []additiveCase{
	{
		name:   "UpdateMediaBuyRequest",
		fresh:  func() any { return new(UpdateMediaBuyRequest) },
		nested: func(v any) any { return &v.(*UpdateMediaBuyRequest).Packages[0] }, strict: true,
		unknown:  `{"media_buy_id":"m","zzz":1}`,
		unknownN: `{"media_buy_id":"m","packages":[{"package_id":"p","zzz":1}]}`,
		number:   `{"media_buy_id":"m","ext":{"n":` + bigNumber + `}}`,
		numberOf: func(v any) any { return v.(*UpdateMediaBuyRequest).Ext.(map[string]any)["n"] },
		null:     `{"media_buy_id":"m","daily_budget_cap":null,"frequency_cap":null,"budget_cap_timezone":null,"bidding":null,"packages":[{"package_id":"p","budget":null,"min_spend_target":null,"daily_budget_cap":null,"bidding":null}]}`,
		zero:     `{"media_buy_id":"m","paused":false,"daily_budget_cap":0,"packages":[{"package_id":"p","budget":0,"paused":false}]}`,
		literal: &UpdateMediaBuyRequest{
			MediaBuyID: "m", Paused: Bool(false), DailyBudgetCap: Float64(0),
			Packages: []PackageUpdate{{PackageID: "p", Budget: Float64(0), Paused: Bool(false)}},
		},
	},
	{
		name:   "PackageUpdate",
		fresh:  func() any { return new(PackageUpdate) },
		nested: func(v any) any { return nil }, strict: true,
		unknown:  `{"package_id":"p","zzz":1}`,
		number:   `{"package_id":"p","context":{"n":` + bigNumber + `}}`,
		numberOf: func(v any) any { return v.(*PackageUpdate).Context.(map[string]any)["n"] },
		null:     `{"package_id":"p","budget":null,"min_spend_target":null,"daily_budget_cap":null,"bidding":null}`,
		zero:     `{"package_id":"p","budget":0,"paused":false}`,
		literal:  &PackageUpdate{PackageID: "p", Budget: Float64(0), Paused: Bool(false)},
	},
	{
		name:   "ControlMediaBuyRequest",
		fresh:  func() any { return new(ControlMediaBuyRequest) },
		nested: func(v any) any { return &v.(*ControlMediaBuyRequest).Packages[0] }, strict: true,
		unknown:  `{"media_buy_id":"m","zzz":1}`,
		unknownN: `{"media_buy_id":"m","packages":[{"package_id":"p","zzz":1}]}`,
		number:   `{"media_buy_id":"m","context":{"n":` + bigNumber + `}}`,
		numberOf: func(v any) any { return v.(*ControlMediaBuyRequest).Context.(map[string]any)["n"] },
		null:     `{"media_buy_id":"m","daily_budget_cap":null,"frequency_cap":null,"budget_cap_timezone":null,"bidding":null,"packages":[{"package_id":"p","budget":null,"min_spend_target":null,"daily_budget_cap":null,"bidding":null}]}`,
		zero:     `{"media_buy_id":"m","paused":false,"daily_budget_cap":0,"packages":[{"package_id":"p","budget":0,"paused":false}]}`,
		literal: &ControlMediaBuyRequest{
			MediaBuyID: "m", Paused: Bool(false), DailyBudgetCap: float64(0),
			Packages: []PackageControl{{PackageID: "p", Budget: float64(0), Paused: Bool(false)}},
		},
	},
	{
		name:   "PackageControl",
		fresh:  func() any { return new(PackageControl) },
		nested: func(v any) any { return nil }, strict: true,
		unknown:  `{"package_id":"p","zzz":1}`,
		number:   `{"package_id":"p","budget":` + bigNumber + `}`,
		numberOf: func(v any) any { return v.(*PackageControl).Budget },
		null:     `{"package_id":"p","budget":null,"min_spend_target":null,"daily_budget_cap":null,"bidding":null}`,
		zero:     `{"package_id":"p","budget":0,"paused":false}`,
		literal:  &PackageControl{PackageID: "p", Budget: float64(0), Paused: Bool(false)},
	},
	{
		name:   "ProductsData",
		fresh:  func() any { return new(ProductsData) },
		nested: func(v any) any { return nil }, strict: true,
		unknown:  `{"status":"completed","zzz":1}`,
		number:   `{"status":"completed","context":{"n":` + bigNumber + `}}`,
		numberOf: func(v any) any { return v.(*ProductsData).Context.(map[string]any)["n"] },
		null:     `{"status":"completed","unchanged":null,"context":null,"sandbox":null}`,
		zero:     `{"status":"completed","sandbox":false}`,
		literal:  &ProductsData{Status: "completed"},
	},
	{
		// Plan has an UnmarshalJSON of its own, which decodes with the default
		// options as before: only what it did before is pinned.
		name:    "Plan",
		fresh:   func() any { return new(Plan) },
		nested:  func(v any) any { return nil },
		null:    `{"plan_id":"p","approved_sellers":null,"human_review_required":null}`,
		zero:    `{"plan_id":"p","human_review_required":false}`,
		literal: &Plan{PlanID: "p"},
	},
}

// additiveLists returns the two lists of v, a pointer to a struct that may not
// have them.
func additiveLists(v any) (null, force []string) {
	rv := reflect.ValueOf(v).Elem()
	if f := rv.FieldByName("NullFields"); f.IsValid() {
		null = f.Interface().([]string)
	}
	if f := rv.FieldByName("ForceSendFields"); f.IsValid() {
		force = f.Interface().([]string)
	}
	return null, force
}

func additiveNoLists(t *testing.T, v any, msg string) {
	t.Helper()
	null, force := additiveLists(v)
	assert.Nil(t, null, "NullFields: %s", msg)
	assert.Nil(t, force, "ForceSendFields: %s", msg)
}

func TestSendFieldsDecodeKeepsDisallowUnknownFields(t *testing.T) {
	for _, tc := range additiveCases {
		if !tc.strict {
			continue
		}
		t.Run(tc.name, func(t *testing.T) {
			for name, wire := range map[string]string{"top level": tc.unknown, "nested package": tc.unknownN} {
				if wire == "" {
					continue
				}
				dec := json.NewDecoder(strings.NewReader(wire))
				dec.DisallowUnknownFields()
				err := dec.Decode(tc.fresh())
				if assert.Error(t, err, name) {
					assert.Contains(t, err.Error(), `unknown field "zzz"`, name)
				}
			}
			// Without the option the same documents decode.
			for _, wire := range []string{tc.unknown, tc.unknownN} {
				if wire != "" {
					require.NoError(t, json.Unmarshal([]byte(wire), tc.fresh()))
				}
			}
		})
	}
}

func TestSendFieldsDecodeKeepsUseNumber(t *testing.T) {
	for _, tc := range additiveCases {
		if !tc.strict {
			continue
		}
		t.Run(tc.name, func(t *testing.T) {
			dec := json.NewDecoder(strings.NewReader(tc.number))
			dec.UseNumber()
			v := tc.fresh()
			require.NoError(t, dec.Decode(v))
			assert.Equal(t, json.Number(bigNumber), tc.numberOf(v))

			// Without the option the value is a float64, as for any `any` field.
			v = tc.fresh()
			require.NoError(t, json.Unmarshal([]byte(tc.number), v))
			assert.IsType(t, float64(0), tc.numberOf(v))
		})
	}
}

func TestSendFieldsDecodeSetsNoListForNullOrFalse(t *testing.T) {
	for _, tc := range additiveCases {
		t.Run(tc.name, func(t *testing.T) {
			for name, wire := range map[string]string{"null": tc.null, "zero or false": tc.zero} {
				v := tc.fresh()
				require.NoError(t, json.Unmarshal([]byte(wire), v), name)
				additiveNoLists(t, v, name)
				if n := tc.nested(v); n != nil {
					additiveNoLists(t, n, name+", packages[0]")
				}
			}

			// A decoded value is DeepEqual to the literal: nothing the literal
			// does not have, so an equality check in a caller's test still holds.
			v := tc.fresh()
			require.NoError(t, json.Unmarshal([]byte(tc.zero), v))
			assert.Equal(t, tc.literal, v)
		})
	}
}

func TestSendFieldsDecodeIntoAReusedValueSetsNoList(t *testing.T) {
	for _, tc := range additiveCases {
		t.Run(tc.name, func(t *testing.T) {
			v := tc.fresh()
			require.NoError(t, json.Unmarshal([]byte(tc.null), v))
			// A second document with none of those keys: nothing is left over
			// from the first as a stale clear or force.
			require.NoError(t, json.Unmarshal([]byte(tc.zero), v))
			additiveNoLists(t, v, "after the second decode")
			if n := tc.nested(v); n != nil {
				additiveNoLists(t, n, "packages[0] after the second decode")
			}

			// A list the caller set is the caller's: decoding does not touch it.
			// (Plan's UnmarshalJSON replaces the whole value, as it did before.)
			if !tc.strict {
				return
			}
			v = tc.fresh()
			rv := reflect.ValueOf(v).Elem()
			for _, name := range []string{"NullFields", "ForceSendFields"} {
				if f := rv.FieldByName(name); f.IsValid() {
					f.Set(reflect.ValueOf([]string{"Kept"}))
				}
			}
			require.NoError(t, json.Unmarshal([]byte(tc.null), v))
			null, force := additiveLists(v)
			for _, got := range [][]string{null, force} {
				if got != nil {
					assert.Equal(t, []string{"Kept"}, got)
				}
			}
			if n, f := additiveLists(v); n == nil && f == nil {
				t.Error("a list the caller set was cleared")
			}
		})
	}
}
