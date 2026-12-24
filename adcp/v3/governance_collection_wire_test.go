package adcp

import (
	"encoding/json"
	"strings"
	"testing"

	"github.com/stretchr/testify/require"
)

// Wire bugs in the governance and collection types (adcontextprotocol/adcp-go#611):
// GovernanceAccount dropped account_id, currency, operator_unit, sandbox and
// timezone; GovernanceAccountInput sent brand and operator, keys its closed
// schema item does not have, and could omit the required account;
// GovernanceAgent sent categories and dropped authentication; Plan sent
// human_override; CollectionList sent principal and dropped account. Each
// fixture is valid against the bundled schema.

const (
	govRequestRef     = "account/sync-governance-request.json"
	govRequestItemRef = govRequestRef + "#/properties/accounts/items"
	govRequestAgent   = govRequestItemRef + "/properties/governance_agents/items"
	govAuthRef        = govRequestAgent + "/properties/authentication"
	govResponseItem   = "account/sync-governance-response.json#/oneOf/0/properties/accounts/items"
	govResponseAcct   = govResponseItem + "/properties/account"
	govResponseAgent  = govResponseItem + "/properties/governance_agents/items"
	collectionListRef = "collection/collection-list.json"
	planItemRef       = "governance/sync-plans-request.json#/properties/plans/items"
)

// A 32-character credential: the schema's minimum.
const govCredential = "cxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"

const govAuthJSON = `{"schemes":["Bearer"],"credentials":"` + govCredential + `"}`

const govNaturalKeyJSON = `{
	"brand":{"domain":"nova-athletics.example","brand_id":"spark","countries":["NL"]},
	"operator":"pinnacle-media.com",
	"operator_unit":{"id":"234284238","name":"Nova EMEA"},
	"currency":"EUR",
	"timezone":"Europe/Amsterdam",
	"sandbox":true
}`

func marshalWire(t *testing.T, v any) (string, map[string]any) {
	t.Helper()
	raw, err := json.Marshal(v)
	require.NoError(t, err)
	var wire map[string]any
	require.NoError(t, json.Unmarshal(raw, &wire))

	return string(raw), wire
}

func TestGovernanceAccountRoundTrip(t *testing.T) {
	t.Run("every property of the natural key", func(t *testing.T) {
		a := requireRoundTrip[GovernanceAccount](t, govResponseAcct, govNaturalKeyJSON)
		require.Equal(t, OperatorUnit{ID: "234284238", Name: "Nova EMEA"}, *a.OperatorUnit)
		require.Equal(t, "EUR", a.Currency)
		require.Equal(t, "Europe/Amsterdam", a.Timezone)
		require.NotNil(t, a.Sandbox)
		require.True(t, *a.Sandbox)
	})

	t.Run("account_id alone", func(t *testing.T) {
		a := requireRoundTrip[GovernanceAccount](t, govResponseAcct, `{"account_id":"acct-social-001"}`)
		require.Equal(t, "acct-social-001", a.AccountID)
		require.Nil(t, a.Sandbox)
	})

	t.Run("an explicit sandbox false survives", func(t *testing.T) {
		a := requireRoundTrip[GovernanceAccount](t, govResponseAcct,
			`{"brand":{"domain":"acme-corp.com"},"operator":"acme-corp.com","sandbox":false}`)
		require.NotNil(t, a.Sandbox)
		require.False(t, *a.Sandbox)
	})

	t.Run("a built account validates", func(t *testing.T) {
		raw, _ := marshalWire(t, GovernanceAccount{AccountID: "acct-1"})
		assertSchemaValid(t, govResponseAcct, []byte(raw))
		require.JSONEq(t, `{"account_id":"acct-1"}`, raw)
	})
}

func TestGovernanceAccountIgnoresUnknownKeys(t *testing.T) {
	var a GovernanceAccount
	require.NoError(t, json.Unmarshal([]byte(
		`{"account_id":"acct-1","x_account_future":{"a":1}}`), &a))
	require.Equal(t, "acct-1", a.AccountID)
}

func TestGovernanceAgentRoundTrip(t *testing.T) {
	t.Run("request form with authentication", func(t *testing.T) {
		a := requireRoundTrip[GovernanceAgent](t, govRequestAgent,
			`{"url":"https://governance.pinnacle-media.com","authentication":`+govAuthJSON+`}`)
		require.Equal(t, "https://governance.pinnacle-media.com", a.URL)
		require.NotNil(t, a.Authentication)
		require.Equal(t, []string{"Bearer"}, a.Authentication.Schemes)
		require.Equal(t, govCredential, a.Authentication.Credentials)
	})

	t.Run("response form is url only", func(t *testing.T) {
		a := requireRoundTrip[GovernanceAgent](t, govResponseAgent, `{"url":"https://governance.pinnacle-media.com"}`)
		require.Nil(t, a.Authentication)
	})

	t.Run("authentication on its own", func(t *testing.T) {
		auth := requireRoundTrip[GovernanceAgentAuthentication](t, govAuthRef, govAuthJSON)
		require.Equal(t, []string{"Bearer"}, auth.Schemes)
	})

	t.Run("a nil authentication is omitted, not null", func(t *testing.T) {
		_, wire := marshalWire(t, GovernanceAgent{URL: "https://governance.pinnacle-media.com"})
		require.NotContains(t, wire, "authentication")
	})
}

// categories is not a property of either wire item: it is never sent, but an
// older payload that carries it still fills the field, as before. It maps to
// no schema field.
func TestGovernanceAgentDeprecatedCategories(t *testing.T) {
	raw, wire := marshalWire(t, GovernanceAgent{
		URL:            "https://governance.pinnacle-media.com",
		Authentication: &GovernanceAgentAuthentication{Schemes: []string{"Bearer"}, Credentials: govCredential},
		Categories:     []string{"budget", "brand_safety"},
	})
	require.NotContains(t, wire, "categories")
	assertSchemaValid(t, govRequestAgent, []byte(raw))

	var a GovernanceAgent
	require.NoError(t, json.Unmarshal([]byte(
		`{"url":"https://governance.pinnacle-media.com","categories":["budget"],"x_agent_future":1}`), &a))
	require.Equal(t, "https://governance.pinnacle-media.com", a.URL)
	require.Equal(t, []string{"budget"}, a.Categories)

	// Read back and sent again, the legacy key is gone.
	_, wire = marshalWire(t, a)
	require.NotContains(t, wire, "categories")
}

// The result item is closed and url only. A result built from the request's
// agents must neither fail the schema nor echo the buyer's credential.
func TestGovernanceResultDropsAgentAuthentication(t *testing.T) {
	res := GovernanceResult{
		Account: &GovernanceAccount{AccountID: "acct-1"},
		Status:  "synced",
		GovernanceAgents: []GovernanceAgent{{
			URL:            "https://governance.pinnacle-media.com",
			Authentication: &GovernanceAgentAuthentication{Schemes: []string{"Bearer"}, Credentials: govCredential},
			Categories:     []string{"budget"},
		}},
	}
	raw, _ := marshalWire(t, res)
	assertSchemaValid(t, govResponseItem, []byte(raw))
	require.NotContains(t, raw, govCredential)
	require.NotContains(t, raw, "authentication")
	require.JSONEq(t, `{"account":{"account_id":"acct-1"},"status":"synced","governance_agents":[{"url":"https://governance.pinnacle-media.com"}]}`, raw)
	// The caller's slice is not rewritten.
	require.NotNil(t, res.GovernanceAgents[0].Authentication)

}

// A failed result must carry errors and must not carry governance_agents, not
// even as null.
func TestGovernanceResultFailedCarriesErrors(t *testing.T) {
	raw, wire := marshalWire(t, GovernanceResult{
		Account: &GovernanceAccount{AccountID: "acct-1"},
		Status:  "failed",
		Errors:  []AdcpError{{"code": "ACCOUNT_NOT_FOUND", "message": "account not found"}},
	})
	assertSchemaValid(t, govResponseItem, []byte(raw))
	require.NotContains(t, wire, "governance_agents")

	r := requireRoundTrip[GovernanceResult](t, govResponseItem, raw)
	require.Equal(t, "ACCOUNT_NOT_FOUND", r.Errors[0]["code"])
}

func TestGovernanceAccountInputRoundTrip(t *testing.T) {
	t.Run("natural key and an authenticated agent", func(t *testing.T) {
		in := requireRoundTrip[GovernanceAccountInput](t, govRequestItemRef, `{
			"account":`+govNaturalKeyJSON+`,
			"governance_agents":[{"url":"https://governance.pinnacle-media.com","authentication":`+govAuthJSON+`}]
		}`)
		require.Equal(t, "EUR", in.Account.Currency)
		require.Len(t, in.GovernanceAgents, 1)
		require.Equal(t, govCredential, in.GovernanceAgents[0].Authentication.Credentials)
	})

	t.Run("through the whole request", func(t *testing.T) {
		req := requireRoundTrip[SyncGovernanceRequest](t, govRequestRef, `{
			"idempotency_key":"gov-sync-0000000001",
			"accounts":[{
				"account":{"account_id":"acct-social-001"},
				"governance_agents":[{"url":"https://governance.pinnacle-media.com","authentication":`+govAuthJSON+`}]
			}]
		}`)
		require.Len(t, req.Accounts, 1)
		require.Equal(t, "acct-social-001", req.Accounts[0].Account.AccountID)
	})
}

// account is required: it is encoded even when empty, and the encoder does not
// quietly make a nil account valid.
func TestGovernanceAccountInputAlwaysEmitsAccount(t *testing.T) {
	agents := []GovernanceAgent{{
		URL:            "https://governance.pinnacle-media.com",
		Authentication: &GovernanceAgentAuthentication{Schemes: []string{"Bearer"}, Credentials: govCredential},
	}}

	t.Run("a nil account encodes as null", func(t *testing.T) {
		raw, wire := marshalWire(t, GovernanceAccountInput{GovernanceAgents: agents})
		require.Contains(t, wire, "account")
		require.Nil(t, wire["account"])
		require.Error(t, validateAgainstSchema(govRequestItemRef, []byte(raw)))
	})

	t.Run("an empty account encodes as an object", func(t *testing.T) {
		_, wire := marshalWire(t, GovernanceAccountInput{Account: &GovernanceAccount{}, GovernanceAgents: agents})
		require.Equal(t, map[string]any{}, wire["account"])
	})

	t.Run("a set account validates", func(t *testing.T) {
		raw, _ := marshalWire(t, GovernanceAccountInput{Account: &GovernanceAccount{AccountID: "acct-1"}, GovernanceAgents: agents})
		assertSchemaValid(t, govRequestItemRef, []byte(raw))
	})

	t.Run("through a pointer and a slice", func(t *testing.T) {
		in := GovernanceAccountInput{Account: &GovernanceAccount{AccountID: "acct-1"}, GovernanceAgents: agents}
		raw, err := json.Marshal(&in)
		require.NoError(t, err)
		assertSchemaValid(t, govRequestItemRef, raw)

		raw, err = json.Marshal(SyncGovernanceRequest{IdempotencyKey: "gov-sync-0000000001", Accounts: []GovernanceAccountInput{in}})
		require.NoError(t, err)
		assertSchemaValid(t, govRequestRef, raw)
	})
}

// brand and operator are not properties of the closed accounts item. They are
// never sent as keys of their own. A caller that sets only them gets them as
// the account's brand and operator, the natural key the schema's account holds;
// a set Account wins. Decoding still fills Brand and Operator from an older
// payload's top-level keys, and does not mirror Account into them.
func TestGovernanceAccountInputDeprecatedBrandOperator(t *testing.T) {
	brand := &BrandReference{Domain: "nova-athletics.example"}
	agents := []GovernanceAgent{{
		URL:            "https://governance.pinnacle-media.com",
		Authentication: &GovernanceAgentAuthentication{Schemes: []string{"Bearer"}, Credentials: govCredential},
	}}

	t.Run("only the deprecated fields are set", func(t *testing.T) {
		in := GovernanceAccountInput{Brand: brand, Operator: "pinnacle-media.com", GovernanceAgents: agents}
		raw, wire := marshalWire(t, in)
		assertSchemaValid(t, govRequestItemRef, []byte(raw))
		require.NotContains(t, wire, "brand")
		require.NotContains(t, wire, "operator")
		require.Equal(t, map[string]any{
			"brand":    map[string]any{"domain": "nova-athletics.example"},
			"operator": "pinnacle-media.com",
		}, wire["account"])
		// The caller's value is not rewritten.
		require.Nil(t, in.Account)
	})

	t.Run("a set Account wins", func(t *testing.T) {
		in := GovernanceAccountInput{
			Account:          &GovernanceAccount{AccountID: "acct-1"},
			Brand:            brand,
			Operator:         "pinnacle-media.com",
			GovernanceAgents: agents,
		}
		raw, wire := marshalWire(t, in)
		assertSchemaValid(t, govRequestItemRef, []byte(raw))
		require.Equal(t, map[string]any{"account_id": "acct-1"}, wire["account"])
		require.NotContains(t, wire, "brand")
		require.NotContains(t, wire, "operator")
	})

	t.Run("a legacy top-level brand and operator still fill the fields on decode", func(t *testing.T) {
		var in GovernanceAccountInput
		require.NoError(t, json.Unmarshal([]byte(
			`{"brand":{"domain":"nova-athletics.example"},"operator":"pinnacle-media.com","governance_agents":[{"url":"https://governance.pinnacle-media.com"}],"x_item_future":1}`), &in))
		require.Equal(t, "nova-athletics.example", in.Brand.Domain)
		require.Equal(t, "pinnacle-media.com", in.Operator)
		require.Nil(t, in.Account)
		require.Len(t, in.GovernanceAgents, 1)

		// Sent again it uses the schema's shape.
		raw, wire := marshalWire(t, in)
		require.NotContains(t, wire, "brand")
		require.NotContains(t, wire, "operator")
		require.Equal(t, "pinnacle-media.com", wire["account"].(map[string]any)["operator"])
		require.Contains(t, raw, `"governance_agents"`)
	})

	t.Run("Account is not mirrored into the deprecated fields", func(t *testing.T) {
		var in GovernanceAccountInput
		require.NoError(t, json.Unmarshal([]byte(
			`{"account":{"brand":{"domain":"nova-athletics.example"},"operator":"pinnacle-media.com"}}`), &in))
		require.Equal(t, "pinnacle-media.com", in.Account.Operator)
		require.Nil(t, in.Brand)
		require.Empty(t, in.Operator)
	})

	t.Run("a malformed item is an error", func(t *testing.T) {
		var in GovernanceAccountInput
		require.Error(t, json.Unmarshal([]byte(`{"operator":1}`), &in))
	})
}

func TestCollectionListRoundTrip(t *testing.T) {
	t.Run("account as the seller-assigned id", func(t *testing.T) {
		l := requireRoundTrip[CollectionList](t, collectionListRef, `{
			"list_id":"list-1",
			"name":"Prime shows",
			"description":"Shows for the autumn push",
			"account":{"account_id":"acct-1"},
			"brand":{"domain":"nova-athletics.example"},
			"webhook_url":"https://buyer.example/hooks/lists",
			"cache_duration_hours":168,
			"created_at":"2026-11-01T00:00:00Z",
			"updated_at":"2026-11-02T00:00:00Z",
			"collection_count":12
		}`)
		require.Equal(t, "acct-1", l.Account.AccountID)
	})

	t.Run("account as the natural key", func(t *testing.T) {
		l := requireRoundTrip[CollectionList](t, collectionListRef, `{"list_id":"list-1","name":"Prime shows","account":`+govNaturalKeyJSON+`}`)
		require.Equal(t, "EUR", l.Account.Currency)
		require.Equal(t, "pinnacle-media.com", l.Account.Operator)
	})

	t.Run("an absent account stays absent", func(t *testing.T) {
		l := requireRoundTrip[CollectionList](t, collectionListRef, `{"list_id":"list-1","name":"Prime shows"}`)
		require.Nil(t, l.Account)
	})
}

// principal is not a property of collection-list.json. It is never sent, but an
// older payload that carries it still fills the field. The schema's account is
// a reference to an advertiser account, not a principal identifier, so a value
// set only in Principal is not copied into it.
func TestCollectionListDeprecatedPrincipal(t *testing.T) {
	raw, wire := marshalWire(t, CollectionList{ListID: "list-1", Name: "Prime shows", Principal: "buyer-1"})
	require.NotContains(t, wire, "principal")
	require.NotContains(t, wire, "account")
	require.NotContains(t, raw, "buyer-1")
	assertSchemaValid(t, collectionListRef, []byte(raw))

	var l CollectionList
	require.NoError(t, json.Unmarshal([]byte(
		`{"list_id":"list-1","name":"Prime shows","principal":"buyer-1","x_list_future":1}`), &l))
	require.Equal(t, "list-1", l.ListID)
	require.Equal(t, "buyer-1", l.Principal)
	require.Nil(t, l.Account)

	// Read back and sent again, the legacy key is gone.
	_, wire = marshalWire(t, l)
	require.NotContains(t, wire, "principal")

	require.Error(t, json.Unmarshal([]byte(`{"list_id":1}`), &l))
}

// Plan.human_override is not a property of the closed plan item. It is never
// sent, but an older payload that carries it still fills the field, so
// Plan.Validate on a decoded plan behaves as before.
func TestPlanHumanOverrideIsNotOnTheWire(t *testing.T) {
	override := &HumanOverride{
		Reason:     "DPO reviewed and approved automated processing under Art 22(2)(a)",
		Approver:   "dpo@example.com",
		ApprovedAt: "2026-04-15T12:00:00Z",
	}

	t.Run("not encoded, and the plan validates against the schema", func(t *testing.T) {
		p := validPlan()
		p.ApprovedSellers = []string{}
		p.HumanOverride = override
		raw, wire := marshalWire(t, p)
		require.NotContains(t, wire, "human_override")
		require.False(t, strings.Contains(raw, "human_override"))
		assertSchemaValid(t, planItemRef, []byte(raw))

		bare := validPlan()
		bare.ApprovedSellers = []string{}
		bareRaw, _ := marshalWire(t, bare)
		require.JSONEq(t, bareRaw, raw)
	})

	t.Run("still read from an older payload", func(t *testing.T) {
		p := validPlan()
		p.ApprovedSellers = []string{}
		raw, err := json.Marshal(p)
		require.NoError(t, err)

		var wire map[string]any
		require.NoError(t, json.Unmarshal(raw, &wire))
		wire["human_override"] = map[string]any{
			"reason":      override.Reason,
			"approver":    override.Approver,
			"approved_at": override.ApprovedAt,
		}
		withKey, err := json.Marshal(wire)
		require.NoError(t, err)

		var decoded Plan
		require.NoError(t, json.Unmarshal(withKey, &decoded))
		require.Equal(t, override, decoded.HumanOverride)
		require.Equal(t, "plan-1", decoded.PlanID)
		require.Empty(t, decoded.Validate())

		// A legacy override that is too thin is still rejected by Validate.
		wire["human_override"] = map[string]any{"reason": "ok", "approver": "dpo@example.com"}
		thin, err := json.Marshal(wire)
		require.NoError(t, err)
		var thinPlan Plan
		require.NoError(t, json.Unmarshal(thin, &thinPlan))
		require.True(t, hasCode(thinPlan.Validate(), "human_override.reason", "INVALID_OVERRIDE"))

		// Sent again, the key is gone.
		_, again := marshalWire(t, decoded)
		require.NotContains(t, again, "human_override")

		require.Error(t, json.Unmarshal([]byte(`{"plan_id":1}`), &Plan{}))
	})

	t.Run("Validate behaves as before with the field set", func(t *testing.T) {
		valid := validPlan()
		valid.HumanOverride = override
		require.Empty(t, valid.Validate())

		for name, o := range map[string]*HumanOverride{
			"empty":         {},
			"short reason":  {Reason: "ok", Approver: "dpo@example.com"},
			"bad timestamp": {Reason: override.Reason, Approver: override.Approver, ApprovedAt: "not a timestamp"},
		} {
			t.Run(name, func(t *testing.T) {
				p := validPlan()
				p.HumanOverride = o
				errs := p.Validate()
				require.NotEmpty(t, errs)
				for _, e := range errs {
					require.Equal(t, "INVALID_OVERRIDE", e.Code)
					require.True(t, strings.HasPrefix(e.Field, "human_override."), e.Field)
				}

				// The same plan, sent and read back, has lost the override
				// (it is not on the wire): the errors came from the Go field.
				raw, err := json.Marshal(p)
				require.NoError(t, err)
				var back Plan
				require.NoError(t, json.Unmarshal(raw, &back))
				require.Empty(t, back.Validate())
			})
		}
	})
}
