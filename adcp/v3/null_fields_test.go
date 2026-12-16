package adcp

import (
	"context"
	"encoding/json"
	"reflect"
	"sort"
	"strings"
	"testing"
	"time"

	"github.com/adcontextprotocol/adcp-go/adcp/v3/idempotency"
	"github.com/google/jsonschema-go/jsonschema"
	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

// The 16 request properties whose schema accepts null (the generator derives
// the list; this table pins it). For each, the request is sent with the
// property omitted, as null, as a zero value and as a value; each is valid
// against the bundle. The lists are for sending: decoding does not fill them, so
// a received null reads as an absent key.
const (
	updateRequestSchema = "media-buy/update-media-buy-request.json"

	updateBase  = `{"idempotency_key":"update-mb-0000001","account":{"account_id":"acc_1"},"media_buy_id":"mb_1","paused":true}`
	updatePkg   = `{"idempotency_key":"update-mb-0000001","account":{"account_id":"acc_1"},"media_buy_id":"mb_1","packages":[{"package_id":"pkg_1","paused":true}]}`
	controlBase = `{"idempotency_key":"control-mb-0000001","account":{"account_id":"acc_1"},"media_buy_id":"mb_1","revision":1,"paused":true}`
	controlPkg  = `{"idempotency_key":"control-mb-0000001","account":{"account_id":"acc_1"},"media_buy_id":"mb_1","revision":1,"packages":[{"package_id":"pkg_1","paused":true}]}`

	frequencyCapJSON = `{"max_impressions":3,"per":"devices","window":{"interval":1,"unit":"days"}}`
	biddingJSON      = `{"automatic":true}`
)

type nullFieldCase struct {
	typeName string
	schema   string
	base     string
	pkg      bool   // the property is on packages[0]
	goName   string // the Go field name, as NullFields names it
	jsonName string
	value    string
	zero     string // "" where the schema refuses a zero value (an empty string, an empty object)
}

var nullFieldCases = []nullFieldCase{
	{"UpdateMediaBuyRequest", updateRequestSchema, updateBase, false, "DailyBudgetCap", "daily_budget_cap", `250.5`, `0`},
	{"UpdateMediaBuyRequest", updateRequestSchema, updateBase, false, "BudgetCapTimezone", "budget_cap_timezone", `"Europe/Berlin"`, ``},
	{"UpdateMediaBuyRequest", updateRequestSchema, updateBase, false, "FrequencyCap", "frequency_cap", frequencyCapJSON, ``},
	{"UpdateMediaBuyRequest", updateRequestSchema, updateBase, false, "Bidding", "bidding", biddingJSON, ``},

	{"PackageUpdate", updateRequestSchema, updatePkg, true, "Budget", "budget", `1200`, `0`},
	{"PackageUpdate", updateRequestSchema, updatePkg, true, "MinSpendTarget", "min_spend_target", `500`, `0`},
	{"PackageUpdate", updateRequestSchema, updatePkg, true, "DailyBudgetCap", "daily_budget_cap", `50`, `0`},
	{"PackageUpdate", updateRequestSchema, updatePkg, true, "Bidding", "bidding", biddingJSON, ``},

	{"ControlMediaBuyRequest", controlRequestSchema, controlBase, false, "DailyBudgetCap", "daily_budget_cap", `250.5`, `0`},
	{"ControlMediaBuyRequest", controlRequestSchema, controlBase, false, "BudgetCapTimezone", "budget_cap_timezone", `"Europe/Berlin"`, ``},
	{"ControlMediaBuyRequest", controlRequestSchema, controlBase, false, "FrequencyCap", "frequency_cap", frequencyCapJSON, ``},
	{"ControlMediaBuyRequest", controlRequestSchema, controlBase, false, "Bidding", "bidding", biddingJSON, ``},

	{"PackageControl", controlRequestSchema, controlPkg, true, "Budget", "budget", `1200`, `0`},
	{"PackageControl", controlRequestSchema, controlPkg, true, "MinSpendTarget", "min_spend_target", `500`, `0`},
	{"PackageControl", controlRequestSchema, controlPkg, true, "DailyBudgetCap", "daily_budget_cap", `50`, `0`},
	{"PackageControl", controlRequestSchema, controlPkg, true, "Bidding", "bidding", biddingJSON, ``},
}

// withMember returns base with one more member, on the request or on
// packages[0], as compact JSON in a fixed key order.
func withMember(t *testing.T, base string, pkg bool, key, raw string) string {
	t.Helper()
	var doc map[string]json.RawMessage
	require.NoError(t, json.Unmarshal([]byte(base), &doc))
	if pkg {
		var pkgs []map[string]json.RawMessage
		require.NoError(t, json.Unmarshal(doc["packages"], &pkgs))
		pkgs[0][key] = json.RawMessage(raw)
		b, err := json.Marshal(pkgs)
		require.NoError(t, err)
		doc["packages"] = b
	} else {
		doc[key] = json.RawMessage(raw)
	}
	b, err := json.Marshal(doc)
	require.NoError(t, err)
	return string(b)
}

// decodeRequest decodes wire into a new value of the case's request type and
// returns the request, the struct that holds the property (the request, or
// packages[0]) and that struct's NullFields, which decoding never fills.
func decodeRequest(t *testing.T, tc nullFieldCase, wire string) (req any, holder reflect.Value, nulls *[]string) {
	t.Helper()
	switch tc.schema {
	case updateRequestSchema:
		r := new(UpdateMediaBuyRequest)
		require.NoError(t, json.Unmarshal([]byte(wire), r))
		req, holder = r, reflect.ValueOf(r).Elem()
		if tc.pkg {
			holder = reflect.ValueOf(&r.Packages[0]).Elem()
		}
	default:
		r := new(ControlMediaBuyRequest)
		require.NoError(t, json.Unmarshal([]byte(wire), r))
		req, holder = r, reflect.ValueOf(r).Elem()
		if tc.pkg {
			holder = reflect.ValueOf(&r.Packages[0]).Elem()
		}
	}
	nulls = holder.FieldByName("NullFields").Addr().Interface().(*[]string)
	return req, holder, nulls
}

func TestNullFieldsAreDeclaredOnExactlyTheNullableRequestStructs(t *testing.T) {
	want := map[string][]string{
		"UpdateMediaBuyRequest":  {"BudgetCapTimezone", "Bidding", "DailyBudgetCap", "FrequencyCap"},
		"PackageUpdate":          {"Bidding", "Budget", "DailyBudgetCap", "MinSpendTarget"},
		"ControlMediaBuyRequest": {"BudgetCapTimezone", "Bidding", "DailyBudgetCap", "FrequencyCap"},
		"PackageControl":         {"Bidding", "Budget", "DailyBudgetCap", "MinSpendTarget"},
	}
	for _, fields := range want {
		sort.Strings(fields)
	}
	types := map[string]reflect.Type{
		"UpdateMediaBuyRequest":  reflect.TypeFor[UpdateMediaBuyRequest](),
		"PackageUpdate":          reflect.TypeFor[PackageUpdate](),
		"ControlMediaBuyRequest": reflect.TypeFor[ControlMediaBuyRequest](),
		"PackageControl":         reflect.TypeFor[PackageControl](),
	}
	for name, typ := range types {
		f, ok := typ.FieldByName("NullFields")
		require.True(t, ok, name)
		assert.Equal(t, reflect.TypeFor[[]string](), f.Type)
		assert.Equal(t, "-", f.Tag.Get("json"), "%s.NullFields is not on the wire", name)
		got := strings.Split(f.Tag.Get("adcp"), ",")
		sort.Strings(got)
		assert.Equal(t, want[name], got, name)
		_, hasForce := typ.FieldByName("ForceSendFields")
		assert.False(t, hasForce, "%s has no field whose zero value is a value of its own", name)

		// Each accepted name is a field whose json tag is on the wire.
		for _, n := range got {
			sf, ok := typ.FieldByName(n)
			require.True(t, ok, "%s.%s", name, n)
			assert.NotEqual(t, "-", sf.Tag.Get("json"))
		}
	}

	// The table below covers each of the 16 once.
	covered := map[string][]string{}
	for _, tc := range nullFieldCases {
		covered[tc.typeName] = append(covered[tc.typeName], tc.goName)
	}
	for name, fields := range covered {
		sort.Strings(fields)
		assert.Equal(t, want[name], fields, name)
	}
	assert.Len(t, nullFieldCases, 16)
}

func TestNullFieldsOmittedNullZeroAndValue(t *testing.T) {
	requireSchemaBundle(t)
	for _, tc := range nullFieldCases {
		t.Run(tc.typeName+"."+tc.goName, func(t *testing.T) {
			// Omitted: nothing is sent and nothing is recorded.
			assertSchemaValid(t, tc.schema, []byte(tc.base))
			req, holder, nulls := decodeRequest(t, tc, tc.base)
			assert.Nil(t, *nulls)
			assert.True(t, holder.FieldByName(tc.goName).IsZero())
			out, err := json.Marshal(req)
			require.NoError(t, err)
			assert.JSONEq(t, tc.base, string(out))
			assert.NotContains(t, string(out), tc.jsonName)

			// Null, built by the buyer: the field is empty and named.
			nullWire := withMember(t, tc.base, tc.pkg, tc.jsonName, "null")
			assertSchemaValid(t, tc.schema, []byte(nullWire))
			*nulls = []string{tc.goName}
			sent, err := json.Marshal(req)
			require.NoError(t, err)
			assert.JSONEq(t, nullWire, string(sent))
			assertSchemaValid(t, tc.schema, sent)

			// Null, read by a seller: the field is empty and no list is set, as
			// for omission. Encoding what was read sends nothing for it.
			req, holder, nulls = decodeRequest(t, tc, string(sent))
			assert.Nil(t, *nulls, "decoding does not fill NullFields")
			assert.True(t, holder.FieldByName(tc.goName).IsZero())
			again, err := json.Marshal(req)
			require.NoError(t, err)
			assert.NotContains(t, string(again), tc.jsonName)

			// A value, and a zero value where the schema allows one, are sent
			// as they are and are not recorded as null.
			for name, raw := range map[string]string{"value": tc.value, "zero": tc.zero} {
				if raw == "" {
					continue
				}
				wire := withMember(t, tc.base, tc.pkg, tc.jsonName, raw)
				assertSchemaValid(t, tc.schema, []byte(wire))
				req, holder, nulls = decodeRequest(t, tc, wire)
				assert.Nil(t, *nulls, name)
				assert.False(t, holder.FieldByName(tc.goName).IsZero(), "%s: a zero is a value, not omission", name)
				out, err = json.Marshal(req)
				require.NoError(t, err)
				assert.JSONEq(t, wire, string(out), name)
				assertSchemaValid(t, tc.schema, out)
			}
		})
	}
}

func TestNullFieldsRefuseWhatTheSchemaDoesNotAccept(t *testing.T) {
	for _, tc := range []struct {
		name string
		v    any
		want string
	}{
		{"a required field", &UpdateMediaBuyRequest{NullFields: []string{"MediaBuyID"}}, "UpdateMediaBuyRequest.MediaBuyID does not accept null"},
		{"a field with a value", &UpdateMediaBuyRequest{Paused: Bool(true), NullFields: []string{"Paused"}}, "UpdateMediaBuyRequest.Paused does not accept null"},
		{"a typo", &UpdateMediaBuyRequest{NullFields: []string{"DailyBudgetCpa"}}, `"DailyBudgetCpa" is not a field of UpdateMediaBuyRequest`},
		{"the json name", &UpdateMediaBuyRequest{NullFields: []string{"daily_budget_cap"}}, `"daily_budget_cap" is not a field`},
		{"a cleared field that has a value", &UpdateMediaBuyRequest{DailyBudgetCap: Float64(1), NullFields: []string{"DailyBudgetCap"}}, "UpdateMediaBuyRequest.DailyBudgetCap has a value"},
		{"a value in an any field", &ControlMediaBuyRequest{Bidding: map[string]any{"automatic": true}, NullFields: []string{"Bidding"}}, "ControlMediaBuyRequest.Bidding has a value"},
		{"a package field", &UpdateMediaBuyRequest{Packages: []PackageUpdate{{PackageID: "p", NullFields: []string{"PackageID"}}}}, "PackageUpdate.PackageID does not accept null"},
		{"a package that does not list it", &UpdateMediaBuyRequest{Packages: []PackageUpdate{{PackageID: "p", NullFields: []string{"Impressions"}}}}, "PackageUpdate.Impressions does not accept null"},
		{"a field of the request on a package", &PackageControl{PackageID: "p", NullFields: []string{"FrequencyCap"}}, `"FrequencyCap" is not a field of PackageControl`},
	} {
		t.Run(tc.name, func(t *testing.T) {
			_, err := json.Marshal(tc.v)
			require.ErrorIs(t, err, ErrInvalidSendField)
			assert.Contains(t, err.Error(), tc.want)
		})
	}
}

// A field that already carries its own null (ClearField, which the any fields
// took before the lists) still works without the lists, and naming such a field
// in NullFields is the same request, not an error.
func TestNullFieldsLeaveClearFieldWorking(t *testing.T) {
	cleared := ControlMediaBuyRequest{
		IdempotencyKey: "control-mb-0000008", Account: CanonicalAccountRef{AccountID: "acc_1"},
		MediaBuyID: "mb_1", Revision: 3, DailyBudgetCap: ClearField(),
		Packages: []PackageControl{{PackageID: "pkg_1", Budget: ClearField()}},
	}
	b, err := json.Marshal(cleared)
	require.NoError(t, err)
	assert.JSONEq(t, `{"idempotency_key":"control-mb-0000008","account":{"account_id":"acc_1"},"media_buy_id":"mb_1","revision":3,"daily_budget_cap":null,"packages":[{"package_id":"pkg_1","budget":null}]}`, string(b))

	cleared.NullFields = []string{"DailyBudgetCap"}
	cleared.Packages[0].NullFields = []string{"Budget"}
	both, err := json.Marshal(cleared)
	require.NoError(t, err)
	assert.Equal(t, string(b), string(both))
}

func TestNullFieldsLeaveEncodingUntouchedWhileTheListsAreEmpty(t *testing.T) {
	// The twin has the fields and tags of the request without the lists and
	// without any method: what encoding/json gave before.
	for _, tc := range []struct {
		v    any
		wire string
	}{
		{&UpdateMediaBuyRequest{}, `{"idempotency_key":"k","account":{"account_id":"a"},"media_buy_id":"m","total_budget":{"amount":0,"currency":"EUR"},"daily_budget_cap":0,"frequency_cap":` + frequencyCapJSON + `,"bidding":{"automatic":true},"context":{"a":"<b>&"}}`},
		{&PackageUpdate{}, `{"package_id":"p","budget":0,"min_spend_target":0,"daily_budget_cap":0,"bidding":{"x":1},"paused":false,"keyword_targets_add":[{"keyword":"k","match_type":"exact"}]}`},
		{&ControlMediaBuyRequest{}, `{"idempotency_key":"k","account":{"account_id":"a"},"media_buy_id":"m","revision":1,"daily_budget_cap":0,"budget_cap_timezone":"UTC","frequency_cap":` + frequencyCapJSON + `,"packages":[{"package_id":"p","budget":0}]}`},
		{&PackageControl{}, `{"package_id":"p","budget":0,"daily_budget_cap":7,"min_spend_target":0,"bidding":{"a":[1,2]},"targeting_overlay":{"geo_countries":["DE"],"device_type":null}}`},
	} {
		typ := reflect.TypeOf(tc.v).Elem()
		t.Run(typ.Name(), func(t *testing.T) {
			require.NoError(t, json.Unmarshal([]byte(tc.wire), tc.v))

			twin := reflect.New(twinWithoutLists(typ))
			require.NoError(t, json.Unmarshal([]byte(tc.wire), twin.Interface()))
			want, err := json.Marshal(twin.Interface())
			require.NoError(t, err)
			got, err := json.Marshal(tc.v)
			require.NoError(t, err)
			assert.Equal(t, string(want), string(got))

			want, err = json.MarshalIndent(twin.Interface(), "", " ")
			require.NoError(t, err)
			got, err = json.MarshalIndent(tc.v, "", " ")
			require.NoError(t, err)
			assert.Equal(t, string(want), string(got))
		})
	}
}

// twinWithoutLists is typ with its exported fields and tags, minus the two
// lists, and without methods.
func twinWithoutLists(typ reflect.Type) reflect.Type {
	var fields []reflect.StructField
	for i := range typ.NumField() {
		f := typ.Field(i)
		if f.Name == "NullFields" || f.Name == "ForceSendFields" {
			continue
		}
		fields = append(fields, f)
	}
	return reflect.StructOf(fields)
}

func TestNullFieldsDoNotChangeWhatToolsListAdvertises(t *testing.T) {
	for _, tc := range []struct {
		name   string
		listed string
		real   *jsonschema.Schema
		twin   reflect.Type
	}{
		{"update_media_buy", listedInputSchema[UpdateMediaBuyRequest](t), permissiveSchemaFor[UpdateMediaBuyRequest](), twinWithoutLists(reflect.TypeFor[UpdateMediaBuyRequest]())},
		{"control_media_buy", listedInputSchema[ControlMediaBuyRequest](t), permissiveSchemaFor[ControlMediaBuyRequest](), twinWithoutLists(reflect.TypeFor[ControlMediaBuyRequest]())},
	} {
		t.Run(tc.name, func(t *testing.T) {
			assert.NotContains(t, tc.listed, "NullFields")
			assert.NotContains(t, tc.listed, "ForceSendFields")
			assert.Equal(t, schemaJSON(t, permissiveSchemaForType(tc.twin)), schemaJSON(t, tc.real),
				"the lists are not on the wire, so the input schema is what it was")
		})
	}
}

// ---- A call through MCP decodes as it did before the lists ----

// The handler's request is decoded without the lists: a null, an absent key and
// a zero reach it as nil, nil and a pointer to 0, and no list is set. A handler
// that must tell null from absent reads the raw JSON.
func TestUpdateMediaBuyOverMCPLeavesTheListsEmpty(t *testing.T) {
	server := mcp.NewServer(&mcp.Implementation{Name: "null-fields-test", Version: "v0.0.1"}, nil)
	server.AddReceivingMiddleware(withTestPrincipal("test-buyer"))
	store := idempotency.New(idempotency.Options{Backend: idempotency.NewMemoryBackend(0), TTL: time.Hour})
	var got UpdateMediaBuyRequest
	AddTool(server, "update_media_buy", "Update a media buy", WithIdempotency(store,
		func(_ context.Context, _ *mcp.CallToolRequest, in UpdateMediaBuyRequest) (*mcp.CallToolResult, any, error) {
			got = in
			return &mcp.CallToolResult{}, nil, nil
		}))
	cs := connectInMemory(t, server)

	call := func(args map[string]any) UpdateMediaBuyRequest {
		t.Helper()
		got = UpdateMediaBuyRequest{}
		args["idempotency_key"] = idempotency.Generate()
		args["account"] = map[string]any{"account_id": "acc_1"}
		args["media_buy_id"] = "mb_1"
		res, err := cs.CallTool(context.Background(), &mcp.CallToolParams{Name: "update_media_buy", Arguments: args})
		require.NoError(t, err)
		require.False(t, res.IsError, "%v", res.Content)
		return got
	}

	absent := call(map[string]any{"paused": true})
	assert.Nil(t, absent.DailyBudgetCap)
	assert.Empty(t, absent.NullFields)

	null := call(map[string]any{
		"daily_budget_cap": nil, "bidding": nil,
		"packages": []any{map[string]any{"package_id": "pkg_1", "budget": nil, "paused": false}},
	})
	assert.Nil(t, null.DailyBudgetCap)
	assert.Empty(t, null.NullFields)
	require.Len(t, null.Packages, 1)
	assert.Empty(t, null.Packages[0].NullFields)
	require.NotNil(t, null.Packages[0].Paused)
	assert.False(t, *null.Packages[0].Paused)

	zero := call(map[string]any{"daily_budget_cap": 0, "packages": []any{map[string]any{"package_id": "pkg_1", "budget": 0}}})
	require.NotNil(t, zero.DailyBudgetCap)
	assert.Equal(t, 0.0, *zero.DailyBudgetCap)
	assert.Empty(t, zero.NullFields)
	assert.Empty(t, zero.Packages[0].NullFields)
}
