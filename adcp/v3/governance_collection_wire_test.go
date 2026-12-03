package adcp

import (
	"encoding/json"
	"testing"

	"github.com/stretchr/testify/require"
)

// Governance and collection types dropped schema fields and emitted fields
// the schemas reject (adcontextprotocol/adcp-go#611). Each fixture is valid
// against the bundled schema node the type is paired with and sets every
// property it names, so a field that stops being encoded or decoded fails
// the round trip.

const governanceAccountRef = "account/sync-governance-response.json#/oneOf/0/properties/accounts/items/properties/account"

func TestGovernanceAccountRoundTrip(t *testing.T) {
	t.Run("account_id form", func(t *testing.T) {
		a := requireRoundTrip[GovernanceAccount](t, governanceAccountRef, `{"account_id":"acc_1"}`)
		require.Equal(t, "acc_1", a.AccountID)
	})

	t.Run("natural key form", func(t *testing.T) {
		a := requireRoundTrip[GovernanceAccount](t, governanceAccountRef, `{
			"brand":{"domain":"nova.example"},
			"operator":"op.example",
			"operator_unit":{"id":"u1"},
			"currency":"EUR",
			"timezone":"Europe/Amsterdam",
			"sandbox":true
		}`)
		require.Equal(t, "u1", a.OperatorUnit.ID)
		require.Equal(t, "EUR", a.Currency)
		require.True(t, a.Sandbox)
	})
}

func TestGovernanceAgentAuthenticationRoundTrip(t *testing.T) {
	const ref = "account/sync-governance-request.json#/properties/accounts/items/properties/governance_agents/items"
	agent := requireRoundTrip[GovernanceAgent](t, ref, `{
		"url":"https://gov.example/check",
		"authentication":{"schemes":["Bearer"],"credentials":"0123456789abcdef0123456789abcdef"}
	}`)
	require.NotNil(t, agent.Authentication)
	require.Equal(t, []string{"Bearer"}, agent.Authentication.Schemes)
	require.Equal(t, "0123456789abcdef0123456789abcdef", agent.Authentication.Credentials)
}

func TestGovernanceAgentResponseItemRoundTrip(t *testing.T) {
	// The response item is closed and declares url only: an agent without
	// authentication encodes as just the url.
	const ref = "account/sync-governance-response.json#/oneOf/0/properties/accounts/items/properties/governance_agents/items"
	agent := requireRoundTrip[GovernanceAgent](t, ref, `{"url":"https://gov.example/check"}`)
	require.Nil(t, agent.Authentication)
}

func TestGovernanceAccountInputThroughRequestItem(t *testing.T) {
	const ref = "account/sync-governance-request.json#/properties/accounts/items"
	in := requireRoundTrip[GovernanceAccountInput](t, ref, `{
		"account":{"account_id":"acc_1"},
		"governance_agents":[{
			"url":"https://gov.example/check",
			"authentication":{"schemes":["Bearer"],"credentials":"0123456789abcdef0123456789abcdef"}
		}]
	}`)
	require.Equal(t, "acc_1", in.Account.AccountID)
	require.Len(t, in.GovernanceAgents, 1)
	require.NotNil(t, in.GovernanceAgents[0].Authentication)
}

func TestGovernanceResultThroughResponseItem(t *testing.T) {
	const ref = "account/sync-governance-response.json#/oneOf/0/properties/accounts/items"
	r := requireRoundTrip[GovernanceResult](t, ref, `{
		"account":{"brand":{"domain":"nova.example"},"operator":"op.example","currency":"USD","timezone":"America/New_York"},
		"status":"synced",
		"governance_agents":[{"url":"https://gov.example/check"}]
	}`)
	require.Equal(t, "USD", r.Account.Currency)
	require.Len(t, r.GovernanceAgents, 1)
}

func TestCollectionListAccountRoundTrip(t *testing.T) {
	l := requireRoundTrip[CollectionList](t, "collection/collection-list.json", `{
		"list_id":"l1",
		"name":"Blocklist",
		"account":{"account_id":"acc_1"},
		"brand":{"domain":"nova.example"}
	}`)
	require.NotNil(t, l.Account)
	require.Equal(t, "acc_1", l.Account.AccountID)
}

// The deprecated Go-only fields stay off the wire: both schemas are closed,
// so a categories or principal member is schema-invalid.
func TestGovernanceAndCollectionDeprecatedFieldsStayOffWire(t *testing.T) {
	out, err := json.Marshal(GovernanceAgent{URL: "https://gov.example/check", Categories: []string{"x"}})
	require.NoError(t, err)
	require.NotContains(t, string(out), "categories")

	out, err = json.Marshal(CollectionList{ListID: "l1", Name: "Blocklist", Principal: "p1"})
	require.NoError(t, err)
	require.NotContains(t, string(out), "principal")
}
