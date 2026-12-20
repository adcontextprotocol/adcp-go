//go:build goexperiment.jsonv2

package adcp

import (
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

// encoding/json/v2 is on by default from Go 1.27 and behind GOEXPERIMENT=jsonv2
// before. These tests run it natively, not through the v1 API: the structs with
// NullFields and ForceSendFields implement the v1 Marshaler interface, which v2
// calls, so a buyer's null and false are sent there too. Decoding is v2's own,
// as for any type, and does not fill the lists.

func TestSendFieldsWithNativeJSONv2(t *testing.T) {
	const base = `{"idempotency_key":"update-mb-0000001","account":{"account_id":"acc_1"},"media_buy_id":"mb_1","paused":true`
	for _, tc := range []struct {
		name string
		wire string
		list []string
	}{
		{"omitted", base + `}`, nil},
		{"null", base + `,"daily_budget_cap":null,"bidding":null,"packages":[{"package_id":"pkg_1","budget":null}]}`, []string{"DailyBudgetCap", "Bidding"}},
		{"zero", base + `,"daily_budget_cap":0}`, nil},
	} {
		t.Run(tc.name, func(t *testing.T) {
			// A buyer builds the request with the lists.
			built := UpdateMediaBuyRequest{
				IdempotencyKey: "update-mb-0000001", Account: AccountReference{AccountID: "acc_1"},
				MediaBuyID: "mb_1", Paused: Bool(true), NullFields: tc.list,
			}
			if tc.name == "zero" {
				built.DailyBudgetCap = Float64(0)
			}
			if tc.name == "null" {
				built.Packages = []PackageUpdate{{PackageID: "pkg_1", NullFields: []string{"Budget"}}}
			}
			out, err := jsonv2Marshal(built)
			require.NoError(t, err)
			assert.JSONEq(t, tc.wire, string(out))

			// Decoding fills no list.
			var req UpdateMediaBuyRequest
			require.NoError(t, jsonv2Unmarshal([]byte(tc.wire), &req))
			assert.Nil(t, req.NullFields)
			for _, p := range req.Packages {
				assert.Nil(t, p.NullFields)
			}
		})
	}
}

func TestSendFieldsWithNativeJSONv2Force(t *testing.T) {
	p := validPlan()
	p.ForceSendFields = []string{"HumanReviewRequired"}
	out, err := jsonv2Marshal(p)
	require.NoError(t, err)
	assert.Contains(t, string(out), `"human_review_required":false`)

	var back Plan
	require.NoError(t, jsonv2Unmarshal(out, &back))
	assert.Nil(t, back.ForceSendFields)

	_, err = jsonv2Marshal(UpdateMediaBuyRequest{NullFields: []string{"MediaBuyID"}})
	assert.ErrorIs(t, err, ErrInvalidSendField)
}
