package adcp_test

import (
	"encoding/json"
	"errors"
	"fmt"

	adcp "github.com/adcontextprotocol/adcp-go/adcp/v3"
)

// A buyer clears a cap by naming its field in NullFields, and sends a zero by
// setting it. Nothing is sent for a field that is left alone. The names are Go
// field names, as in Google's API client for Go.
func ExampleUpdateMediaBuyRequest_buyer() {
	update := func() adcp.UpdateMediaBuyRequest {
		return adcp.UpdateMediaBuyRequest{
			IdempotencyKey: "update-0000000000000001",
			Account:        adcp.AccountReference{AccountID: "acc_1"},
			MediaBuyID:     "mb_1",
		}
	}

	leave := update()

	clear := update()
	clear.NullFields = []string{"DailyBudgetCap"} // null removes the cap

	zero := update()
	zero.DailyBudgetCap = adcp.Float64(0) // a zero is a value

	typo := update()
	typo.NullFields = []string{"DailyBudgetCpa"} // refused, not dropped

	for _, req := range []adcp.UpdateMediaBuyRequest{leave, clear, zero, typo} {
		wire, err := json.Marshal(req)
		if err != nil {
			// The text around the error differs between encoding/json v1 and
			// v2; the sentinel does not.
			fmt.Println("refused:", errors.Is(err, adcp.ErrInvalidSendField))
			continue
		}
		fmt.Println(string(wire))
	}
	// Output:
	// {"account":{"account_id":"acc_1"},"media_buy_id":"mb_1","idempotency_key":"update-0000000000000001"}
	// {"account":{"account_id":"acc_1"},"media_buy_id":"mb_1","daily_budget_cap":null,"idempotency_key":"update-0000000000000001"}
	// {"account":{"account_id":"acc_1"},"media_buy_id":"mb_1","daily_budget_cap":0,"idempotency_key":"update-0000000000000001"}
	// refused: true
}

// The lists are for sending. A seller that decodes the request gets nil for a
// null and for an absent key alike, and no list is set. A seller that must tell
// them apart reads the raw JSON.
func ExampleUpdateMediaBuyRequest_seller() {
	for _, wire := range []string{
		`{"media_buy_id":"mb_1"}`,
		`{"media_buy_id":"mb_1","daily_budget_cap":null}`,
		`{"media_buy_id":"mb_1","daily_budget_cap":250}`,
	} {
		var req adcp.UpdateMediaBuyRequest
		if err := json.Unmarshal([]byte(wire), &req); err != nil {
			fmt.Println("error:", err)
			return
		}
		var raw map[string]json.RawMessage
		if err := json.Unmarshal([]byte(wire), &raw); err != nil {
			fmt.Println("error:", err)
			return
		}
		switch {
		case string(raw["daily_budget_cap"]) == "null":
			fmt.Println("remove the cap", req.DailyBudgetCap == nil, len(req.NullFields))
		case req.DailyBudgetCap != nil:
			fmt.Println("set the cap to", *req.DailyBudgetCap)
		default:
			fmt.Println("leave the cap as it is", req.DailyBudgetCap == nil, len(req.NullFields))
		}
	}
	// Output:
	// leave the cap as it is true 0
	// remove the cap true 0
	// set the cap to 250
}

// ForceSendFields sends an optional bool or number that is zero. A plan that
// does not need human review says so, which is not the same as saying nothing.
func ExamplePlan_forceSendFields() {
	plan := adcp.Plan{PlanID: "plan-1", ApprovedSellers: []string{}}
	plan.ForceSendFields = []string{"HumanReviewRequired"}
	wire, err := json.Marshal(plan)
	if err != nil {
		fmt.Println("error:", err)
		return
	}
	var m map[string]any
	if err := json.Unmarshal(wire, &m); err != nil {
		fmt.Println("error:", err)
		return
	}
	fmt.Println(m["human_review_required"])

	plan.ForceSendFields = nil
	wire, _ = json.Marshal(plan)
	m = nil
	_ = json.Unmarshal(wire, &m)
	_, sent := m["human_review_required"]
	fmt.Println(sent)
	// Output:
	// false
	// false
}
