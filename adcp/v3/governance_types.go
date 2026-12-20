package adcp

import "encoding/json"

// Plan is a campaign governance plan — the authorized parameters for a campaign.
// Inline nested object in sync_plans_request.plans; must be hand-written because
// the generator does not descend into inline arrays.
type Plan struct {
	PlanID                     string                `json:"plan_id"`
	Brand                      *BrandReference       `json:"brand"`
	Objectives                 string                `json:"objectives"`
	Budget                     PlanBudget            `json:"budget"`
	Channels                   *PlanChannels         `json:"channels,omitempty"`
	Flight                     PlanFlight            `json:"flight"`
	Countries                  []string              `json:"countries,omitempty"`
	Regions                    []string              `json:"regions,omitempty"`
	PolicyIDs                  []string              `json:"policy_ids,omitempty"`
	PolicyCategories           []string              `json:"policy_categories,omitempty"`
	Audience                   *AudienceConstraints  `json:"audience,omitempty"`
	RestrictedAttributes       []RestrictedAttribute `json:"restricted_attributes,omitempty"`
	RestrictedAttributesCustom []string              `json:"restricted_attributes_custom,omitempty"`
	MinAudienceSize            int                   `json:"min_audience_size,omitempty"`
	HumanReviewRequired        bool                  `json:"human_review_required,omitempty"`
	// HumanOverride is not a property of the sync_plans plan item, which is
	// closed (additionalProperties: false), so it is never sent. It is still
	// read from an older payload that carries human_override, and Plan.Validate
	// still checks it when set. The schema has no field of the same meaning, so
	// nothing is mapped.
	//
	// Deprecated: the schema has no such key; it is not sent (still read from
	// older payloads). Will be removed in the next major version.
	HumanOverride   *HumanOverride   `json:"-"`
	CustomPolicies  []PolicyEntry    `json:"custom_policies,omitempty"`
	ApprovedSellers []string         `json:"approved_sellers"` // No omitempty: nil encodes as null (any seller), [] as no seller approved.
	Delegations     []PlanDelegation `json:"delegations,omitempty"`
	Portfolio       *PlanPortfolio   `json:"portfolio,omitempty"`
	Ext             map[string]any   `json:"ext,omitempty"`
	// ForceSendFields is a list of Go field names (e.g. "HumanReviewRequired")
	// to unconditionally include in requests. By default, fields with empty
	// values are omitted, so HumanReviewRequired false is not sent. Any field in
	// this field's adcp tag that appears in ForceSendFields is sent even when it
	// holds its zero value. It is an error to name a field that is not in the
	// tag. The list is for sending: decoding does not fill it, so a received
	// false is read as not sent. See sendfields.go.
	ForceSendFields []string `json:"-" adcp:"HumanReviewRequired"`
}

// MarshalJSON encodes a plan as encoding/json does, and sends each field that
// ForceSendFields lists even when it is empty. It returns an error for an entry
// it cannot send.
func (p Plan) MarshalJSON() ([]byte, error) {
	type plan Plan
	return marshalSendFields[Plan](plan(p))
}

// UnmarshalJSON decodes a plan and fills the deprecated HumanOverride from a
// legacy human_override key when one is present, as before it left the wire.
func (p *Plan) UnmarshalJSON(data []byte) error {
	type plan Plan
	var d plan
	if err := json.Unmarshal(data, &d); err != nil {
		return err
	}
	var legacy struct {
		HumanOverride *HumanOverride `json:"human_override"`
	}
	if err := json.Unmarshal(data, &legacy); err != nil {
		return err
	}
	d.HumanOverride = legacy.HumanOverride
	*p = Plan(d)

	return nil
}

// PlanBudget authorizes spend for a plan. Exactly one of ReallocationThreshold
// or ReallocationUnlimited must be set (the schema's oneOf constraint).
// Use Validate to enforce this invariant at runtime; struct types alone cannot.
type PlanBudget struct {
	Total                 float64                         `json:"total"`
	Currency              string                          `json:"currency"`
	AccountingMode        string                          `json:"accounting_mode,omitempty"` // gross_commitment (the default when omitted) or verified_net_cost
	PerSellerMaxPct       float64                         `json:"per_seller_max_pct,omitempty"`
	ReallocationThreshold *float64                        `json:"reallocation_threshold,omitempty"`
	ReallocationUnlimited bool                            `json:"reallocation_unlimited,omitempty"`
	Allocations           map[string]PlanBudgetAllocation `json:"allocations,omitempty"`
}

// PlanBudgetAllocation caps spend for a single purchase type within a plan.
type PlanBudgetAllocation struct {
	Amount float64 `json:"amount,omitempty"`
	MaxPct float64 `json:"max_pct,omitempty"`
}

// PlanFlight defines the authorized flight window (ISO 8601 timestamps).
type PlanFlight struct {
	Start string `json:"start"`
	End   string `json:"end"`
}

// PlanChannels constrains channel selection for a plan.
type PlanChannels struct {
	Required   []string                        `json:"required,omitempty"`
	Allowed    []string                        `json:"allowed,omitempty"`
	MixTargets map[string]PlanChannelMixTarget `json:"mix_targets,omitempty"`
}

// PlanChannelMixTarget is a per-channel target allocation range.
type PlanChannelMixTarget struct {
	MinPct float64 `json:"min_pct,omitempty"`
	MaxPct float64 `json:"max_pct,omitempty"`
}

// PlanDelegation grants an agent authority to execute against a plan.
type PlanDelegation struct {
	AgentURL    string                `json:"agent_url"`
	Authority   string                `json:"authority"`
	BudgetLimit *PlanDelegationBudget `json:"budget_limit,omitempty"`
	Markets     []string              `json:"markets,omitempty"`
	ExpiresAt   string                `json:"expires_at,omitempty"`
}

// PlanDelegationBudget caps the budget a delegated agent can commit.
type PlanDelegationBudget struct {
	Amount   float64 `json:"amount"`
	Currency string  `json:"currency"`
}

// PlanPortfolio marks a plan as a portfolio plan governing member plans.
type PlanPortfolio struct {
	MemberPlanIDs    []string                `json:"member_plan_ids"`
	TotalBudgetCap   *PlanPortfolioBudgetCap `json:"total_budget_cap,omitempty"`
	SharedPolicyIDs  []string                `json:"shared_policy_ids,omitempty"`
	SharedExclusions []PolicyEntry           `json:"shared_exclusions,omitempty"`
}

// PlanPortfolioBudgetCap caps aggregate spend across member plans.
type PlanPortfolioBudgetCap struct {
	Amount   float64 `json:"amount"`
	Currency string  `json:"currency"`
}

// HumanOverride records the human approval that downgrades a plan's
// human_review_required from true to false on re-sync. Required as an artifact
// under GDPR Art 22 / EU AI Act Annex III when an override is applied.
type HumanOverride struct {
	Reason     string `json:"reason"`
	Approver   string `json:"approver"`
	ApprovedAt string `json:"approved_at,omitempty"`
}

// DataSubjectContestation is a contestation contact point for data subjects
// (GDPR Art 22(3)). Either URL or Email is required.
type DataSubjectContestation struct {
	URL       string   `json:"url,omitempty"`
	Email     string   `json:"email,omitempty"`
	Languages []string `json:"languages,omitempty"`
}
