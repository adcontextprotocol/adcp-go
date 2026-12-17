package adcp

import (
	"encoding/json"
	"testing"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

// An optional bool or number that is a plain value does not send an explicit
// false or 0: omitempty drops it. ForceSendFields sends it. These are the eight
// fields of adcp-go#614; the two whose struct takes the list are closed here.
// The other six are in structs that are comparable today, which a []string
// field would make non-comparable (see TestComparableStructsStayComparable).
// The lists are for sending: decoding does not fill them.

func TestPlanHumanReviewRequiredFalseIsSentWhenForced(t *testing.T) {
	requireSchemaBundle(t)
	wire := func(extra string) string {
		return `{"plan_id":"plan-1","brand":{"domain":"nova.example"},"objectives":"Q4 awareness push","budget":{"total":1000000,"currency":"USD","reallocation_threshold":50000},"flight":{"start":"2026-04-01T00:00:00Z","end":"2026-06-30T23:59:59Z"},` + extra + `"approved_sellers":null}`
	}

	t.Run("omitted", func(t *testing.T) {
		p := validPlan()
		out, err := json.Marshal(p)
		require.NoError(t, err)
		assert.JSONEq(t, wire(``), string(out))
		assertSchemaValid(t, planItemRef, out)
	})

	t.Run("false, forced", func(t *testing.T) {
		p := validPlan()
		p.ForceSendFields = []string{"HumanReviewRequired"}
		out, err := json.Marshal(p)
		require.NoError(t, err)
		assert.JSONEq(t, wire(`"human_review_required":false,`), string(out))
		assertSchemaValid(t, planItemRef, out)

		// A seller that decodes it reads false, as it reads omission, and no
		// list is set; one that must tell them apart reads the raw JSON.
		var back Plan
		require.NoError(t, json.Unmarshal(out, &back))
		assert.False(t, back.HumanReviewRequired)
		assert.Nil(t, back.ForceSendFields)

		// Plan.Validate reads the field and not the list.
		plain := validPlan()
		assert.Equal(t, plain.Validate(), p.Validate())
	})

	t.Run("false, not forced, is as before", func(t *testing.T) {
		p := validPlan()
		p.HumanReviewRequired = false
		out, err := json.Marshal(p)
		require.NoError(t, err)
		assert.NotContains(t, string(out), "human_review_required")
	})

	t.Run("true", func(t *testing.T) {
		for _, force := range [][]string{nil, {"HumanReviewRequired"}} {
			p := validPlan()
			p.HumanReviewRequired = true
			p.ForceSendFields = force
			out, err := json.Marshal(p)
			require.NoError(t, err)
			assert.JSONEq(t, wire(`"human_review_required":true,`), string(out))
			assertSchemaValid(t, planItemRef, out)

			var back Plan
			require.NoError(t, json.Unmarshal(out, &back))
			assert.True(t, back.HumanReviewRequired)
			assert.Nil(t, back.ForceSendFields)
		}
	})

	t.Run("a typo is refused", func(t *testing.T) {
		p := validPlan()
		p.ForceSendFields = []string{"HumanReviewRequried"}
		_, err := json.Marshal(p)
		require.ErrorIs(t, err, ErrInvalidSendField)
		assert.Contains(t, err.Error(), `"HumanReviewRequried" is not a field of Plan`)

		// A real field the list does not accept is refused too.
		p.ForceSendFields = []string{"PlanID"}
		_, err = json.Marshal(p)
		require.ErrorIs(t, err, ErrInvalidSendField)
		assert.Contains(t, err.Error(), "Plan.PlanID cannot be force-sent")
	})

	t.Run("approved_sellers keeps encoding as it did", func(t *testing.T) {
		p := validPlan()
		p.ApprovedSellers = []string{}
		p.ForceSendFields = []string{"HumanReviewRequired"}
		out, err := json.Marshal(p)
		require.NoError(t, err)
		assert.Contains(t, string(out), `"approved_sellers":[]`)
	})

	t.Run("the deprecated human_override is still read and not sent", func(t *testing.T) {
		var p Plan
		require.NoError(t, json.Unmarshal([]byte(wire(`"human_override":{"approver":"a","reason":"r","approved_at":"2026-01-01T00:00:00Z"},"human_review_required":false,`)), &p))
		require.NotNil(t, p.HumanOverride)
		assert.Nil(t, p.ForceSendFields)
		out, err := json.Marshal(p)
		require.NoError(t, err)
		assert.NotContains(t, string(out), "human_override")
		assert.NotContains(t, string(out), "human_review_required")
	})
}

// An encoding error of the base value is returned, not swallowed.
func TestProductsDataEncodeErrorIsReturned(t *testing.T) {
	d := ProductsData{Status: "completed", Context: make(chan int), ForceSendFields: []string{"Sandbox"}}
	_, err := json.Marshal(d)
	var unsupported *json.UnsupportedTypeError
	require.ErrorAs(t, err, &unsupported)
	_, err = json.Marshal(ProductsData{Status: "completed", Products: []Product{{}}, Context: make(chan int), ForceSendFields: []string{"Sandbox"}})
	require.ErrorAs(t, err, &unsupported)
}

func TestSyncPlansRequestSendsForcedFalsePerPlan(t *testing.T) {
	requireSchemaBundle(t)
	forced, unforced := validPlan(), validPlan()
	forced.PlanID = "plan-forced"
	forced.ForceSendFields = []string{"HumanReviewRequired"}
	req := SyncPlansRequest{IdempotencyKey: "req-0000000000000001", Plans: []Plan{forced, unforced}}
	out, err := json.Marshal(req)
	require.NoError(t, err)
	assertSchemaValid(t, "governance/sync-plans-request.json", out)

	var wire struct {
		Plans []map[string]json.RawMessage `json:"plans"`
	}
	require.NoError(t, json.Unmarshal(out, &wire))
	assert.JSONEq(t, `false`, string(wire.Plans[0]["human_review_required"]))
	assert.NotContains(t, wire.Plans[1], "human_review_required")
}

func TestProductsDataSandboxFalseIsSentWhenForced(t *testing.T) {
	requireSchemaBundle(t)
	standard := func() ProductsData {
		return ProductsData{Status: "completed", CacheScope: "public", Products: []Product{}}
	}

	for _, tc := range []struct {
		name  string
		data  func() ProductsData
		force bool
		want  string
	}{
		{"omitted", standard, false, `{"status":"completed","cache_scope":"public","products":[]}`},
		{"false, forced", standard, true, `{"status":"completed","cache_scope":"public","sandbox":false,"products":[]}`},
		{"unchanged confirmation, forced", func() ProductsData {
			return ProductsData{Status: "completed", Unchanged: Ptr(true), WholesaleFeedVersion: "feed-1", CacheScope: "public"}
		}, true, `{"status":"completed","wholesale_feed_version":"feed-1","cache_scope":"public","unchanged":true,"sandbox":false}`},
	} {
		t.Run(tc.name, func(t *testing.T) {
			d := tc.data()
			if tc.force {
				d.ForceSendFields = []string{"Sandbox"}
			}
			out, err := json.Marshal(d)
			require.NoError(t, err)
			if tc.want != "" {
				assert.JSONEq(t, tc.want, string(out))
			}
			assertSchemaValid(t, getProductsResponseSchema, out)
			if tc.force {
				assert.Contains(t, string(out), `"sandbox":false`)
			} else {
				assert.NotContains(t, string(out), "sandbox")
			}

			// Decoding does not fill the list: the false is read as not sent.
			var back ProductsData
			require.NoError(t, json.Unmarshal(out, &back))
			assert.False(t, back.Sandbox)
			assert.Nil(t, back.ForceSendFields)
		})
	}

	t.Run("with products", func(t *testing.T) {
		d := standard()
		d.Products = []Product{{ProductID: "p1", Name: "n"}}
		d.ForceSendFields = []string{"Sandbox"}
		out, err := json.Marshal(d)
		require.NoError(t, err)
		var wire map[string]json.RawMessage
		require.NoError(t, json.Unmarshal(out, &wire))
		assert.JSONEq(t, `false`, string(wire["sandbox"]))
		assert.Contains(t, string(wire["products"]), `"product_id":"p1"`)
	})

	t.Run("true needs no force", func(t *testing.T) {
		d := standard()
		d.Sandbox = true
		out, err := json.Marshal(d)
		require.NoError(t, err)
		assert.Contains(t, string(out), `"sandbox":true`)
		assertSchemaValid(t, getProductsResponseSchema, out)
		var back ProductsData
		require.NoError(t, json.Unmarshal(out, &back))
		assert.True(t, back.Sandbox)
	})

	t.Run("a typo is an error result, not an empty one", func(t *testing.T) {
		d := standard()
		d.ForceSendFields = []string{"Sandbx"}
		result, out, err := ProductsResponse(&d)
		require.NoError(t, err)
		assert.Nil(t, out)
		require.NotNil(t, result)
		assert.True(t, result.IsError)
		payload, ok := structuredContentMap(t, result)["adcp_error"].(map[string]any)
		require.True(t, ok)
		assert.Equal(t, "INTERNAL_ERROR", payload["code"])
		assert.NotContains(t, payload, "suggestion", "the response goes to a remote buyer: no hint about our fields")
		assert.NotContains(t, result.Content[0].(*mcp.TextContent).Text, "Sandbx", "the entry is not echoed")

		// The same data without the typo is the positive case.
		d.ForceSendFields = []string{"Sandbox"}
		result, out, err = ProductsResponse(&d)
		require.NoError(t, err)
		assert.False(t, result.IsError)
		assert.NotNil(t, out)
		assert.Equal(t, false, structuredContentMap(t, result)["sandbox"])
		assert.Contains(t, result.Content[0].(*mcp.TextContent).Text, `"sandbox":false`)
		raw, err := json.Marshal(out)
		require.NoError(t, err)
		assertSchemaValid(t, getProductsResponseSchema, raw)

		// json.Marshal reports it, wrapped in a *json.MarshalerError.
		d.ForceSendFields = []string{"Sandbx"}
		_, err = json.Marshal(d)
		var me *json.MarshalerError
		require.ErrorAs(t, err, &me)
		require.ErrorIs(t, err, ErrInvalidSendField)
		d.ForceSendFields = []string{"Status"}
		_, err = json.Marshal(d)
		require.ErrorIs(t, err, ErrInvalidSendField)
	})
}

// The six other #614 fields live in structs that are comparable today. A
// []string field makes a struct non-comparable, which breaks callers that use
// == or a map key and is an incompatible change for apidiff, so these structs
// carry no list and the fields stay plain values. This guard stops one from
// getting a list by accident: it fails to compile when a struct stops being
// comparable. Closing them takes a decision on that break (adcp-go#614).
var (
	_ = AccountReference{} == AccountReference{}
	_ = AccountInput{} == AccountInput{}
	_ = CancellationFee{} == CancellationFee{}
	_ = CatalogResult{} == CatalogResult{}

	_ = map[AccountReference]bool{}
	_ = map[AccountInput]bool{}
	_ = map[CancellationFee]bool{}
	_ = map[CatalogResult]bool{}
)

func TestComparableStructsStayComparable(t *testing.T) {
	ref := AccountReference{Operator: "o"}
	same := AccountReference{Operator: "o"}
	assert.True(t, ref == same)
	fee := CancellationFee{Type: "fixed_fee"}
	sameFee := CancellationFee{Type: "fixed_fee"}
	assert.True(t, fee == sameFee)
}

// These fields still cannot send an explicit false or 0, as before. The test
// pins that so closing one is a visible change. CatalogResult's two counts have
// no omitempty, so they are always sent and an unreported count reads as 0.
func TestFieldsWithoutAListKeepTheirEncoding(t *testing.T) {
	for _, tc := range []struct {
		name string
		v    any
		key  string
		sent bool
	}{
		{"AccountReference.sandbox", AccountReference{Operator: "o"}, "sandbox", false},
		{"AccountInput.sandbox", AccountInput{Operator: "o"}, "sandbox", false},
		{"CancellationFee.amount", CancellationFee{Type: "fixed_fee"}, "amount", false},
		{"CancellationFee.rate", CancellationFee{Type: "percent_remaining"}, "rate", false},
		{"CatalogResult.item_count", CatalogResult{CatalogID: "c", Action: "failed"}, "item_count", true},
		{"CatalogResult.items_approved", CatalogResult{CatalogID: "c", Action: "failed"}, "items_approved", true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			out, err := json.Marshal(tc.v)
			require.NoError(t, err)
			var m map[string]any
			require.NoError(t, json.Unmarshal(out, &m))
			_, present := m[tc.key]
			assert.Equal(t, tc.sent, present)
		})
	}
}
