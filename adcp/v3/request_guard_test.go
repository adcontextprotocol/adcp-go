package adcp

import (
	"context"
	"reflect"
	"sync"
	"sync/atomic"
	"testing"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func fieldPaths(fields []VersionedField) []string {
	paths := make([]string, len(fields))
	for i, f := range fields {
		paths[i] = f.Path
	}
	return paths
}

func guardedBuy(overlay any) *CreateMediaBuyRequest {
	return &CreateMediaBuyRequest{Packages: []PackageInput{{ProductID: "p1", TargetingOverlay: overlay}}}
}

func TestCheckRequestForVersionRefusesFieldsA32PeerCannotIgnore(t *testing.T) {
	refused := []struct {
		name  string
		req   any
		paths []string
	}{
		{"targeting list held in an any field",
			guardedBuy(&Targeting{CollectionLists: []CollectionListRef{{AgentURL: "https://a.example", ListID: "l"}}}),
			[]string{"packages[].targeting_overlay.collection_lists"}},
		{"targeting patch given as a map",
			guardedBuy(map[string]any{"collection_lists_exclude": []any{map[string]any{"list_id": "l"}}}),
			[]string{"packages[].targeting_overlay.collection_lists_exclude"}},
		{"gender under demographics",
			guardedBuy(map[string]any{"demographics": map[string]any{"gender": map[string]any{"include": []string{"female"}}}}),
			[]string{"packages[].targeting_overlay.demographics.gender"}},
		{"daypart clock time inside an array of the overlay",
			guardedBuy(&Targeting{DaypartTargets: []DaypartTarget{{StartTime: "19:30"}}}),
			[]string{"packages[].targeting_overlay.daypart_targets[].end_time", "packages[].targeting_overlay.daypart_targets[].start_time"}},
		{"webhook signing profile on a pointer struct",
			&CreateMediaBuyRequest{PushNotificationConfig: &PushNotificationConfig{URL: "https://hook.example", SigningProfile: "adcp/webhook-signing/v1"}},
			[]string{"push_notification_config.signing_profile"}},
		{"webhook operation id on the reporting webhook",
			&CreateMediaBuyRequest{ReportingWebhook: &ReportingWebhook{URL: "https://hook.example", OperationID: "op-1"}},
			[]string{"reporting_webhook.operation_id"}},
		{"filter in list_products",
			&ListProductsRequest{Criteria: &ProductDiscoveryCriteria{ProductIDsExclusive: Bool(true)}},
			[]string{"criteria.product_ids_exclusive"}},
		{"explicit false on a pointer counts as set",
			&ListProductsRequest{Criteria: &ProductDiscoveryCriteria{ProductIDsExclusive: Bool(false)}},
			[]string{"criteria.product_ids_exclusive"}},
	}
	for _, tc := range refused {
		t.Run(tc.name, func(t *testing.T) {
			err := CheckRequestForVersion(tc.req, "3.2")
			require.Error(t, err)
			assert.ErrorIs(t, err, ErrFieldNotInVersion)
			var fe *FieldNotInVersionError
			require.ErrorAs(t, err, &fe)
			assert.Equal(t, "3.2", fe.Version)
			assert.Equal(t, tc.paths, fieldPaths(fe.Fields))
			assert.Equal(t, FieldRefused, fe.Fields[0].Class)
			assert.NotEmpty(t, fe.Fields[0].Reason)
			assert.Contains(t, err.Error(), tc.paths[0])
		})
	}
}

func TestCheckRequestForVersionListsEveryRefusedFieldOnce(t *testing.T) {
	req := guardedBuy(&Targeting{
		CollectionLists: []CollectionListRef{{ListID: "l"}},
		DaypartTargets:  []DaypartTarget{{StartTime: "19:30", EndTime: "22:00"}, {StartTime: "06:00"}},
	})
	req.Packages = append(req.Packages, PackageInput{ProductID: "p2", TargetingOverlay: &Targeting{CollectionLists: []CollectionListRef{{ListID: "m"}}}})
	req.ReportingWebhook = &ReportingWebhook{URL: "https://hook.example", SigningProfile: "adcp/webhook-signing/v1"}

	var fe *FieldNotInVersionError
	require.ErrorAs(t, CheckRequestForVersion(req, "3.2"), &fe)
	assert.Equal(t, []string{
		"packages[].targeting_overlay.collection_lists",
		"packages[].targeting_overlay.daypart_targets[].end_time",
		"packages[].targeting_overlay.daypart_targets[].start_time",
		"reporting_webhook.signing_profile",
	}, fieldPaths(fe.Fields))
}

func TestCheckRequestForVersionVersions(t *testing.T) {
	req := guardedBuy(&Targeting{CollectionLists: []CollectionListRef{{ListID: "l"}}})

	for _, v := range []string{"3.0", "3.1", "3.2", "3.2.2", "3.2-rc.3", "3.1.0-beta.1"} {
		assert.ErrorIs(t, CheckRequestForVersion(req, v), ErrFieldNotInVersion, v)
	}
	for _, v := range []string{"3.3", "3.3.5", "3.3-beta", "3.4", "4.0"} {
		assert.NoError(t, CheckRequestForVersion(req, v), v)
	}
	for _, v := range []string{"", "three", "3", "3.x", "latest"} {
		assert.ErrorIs(t, CheckRequestForVersion(req, v), ErrUnknownADCPVersion, v)
	}
}

func TestCheckRequestForVersionDroppableFieldsAreNotErrors(t *testing.T) {
	req := guardedBuy(&Targeting{GeoValueLabels: map[string]string{"DE": "Germany"}})

	assert.NoError(t, CheckRequestForVersion(req, "3.2"))
	dropped, err := DroppedFieldsForVersion(req, "3.2")
	require.NoError(t, err)
	require.Len(t, dropped, 1)
	assert.Equal(t, "packages[].targeting_overlay.geo_value_labels", dropped[0].Path)
	assert.Equal(t, FieldDroppable, dropped[0].Class)
	assert.NotEmpty(t, dropped[0].Reason)

	// A request with both classes: the check lists the refused one, the report the droppable one.
	both := guardedBuy(&Targeting{GeoValueLabels: map[string]string{"DE": "Germany"}, CollectionLists: []CollectionListRef{{ListID: "l"}}})
	var fe *FieldNotInVersionError
	require.ErrorAs(t, CheckRequestForVersion(both, "3.2"), &fe)
	assert.Equal(t, []string{"packages[].targeting_overlay.collection_lists"}, fieldPaths(fe.Fields))
	dropped, err = DroppedFieldsForVersion(both, "3.2")
	require.NoError(t, err)
	assert.Equal(t, []string{"packages[].targeting_overlay.geo_value_labels"}, fieldPaths(dropped))

	dropped, err = DroppedFieldsForVersion(req, "3.3")
	require.NoError(t, err)
	assert.Empty(t, dropped)
	_, err = DroppedFieldsForVersion(req, "nope")
	assert.ErrorIs(t, err, ErrUnknownADCPVersion)
	listing := &ListProductsRequest{IncludeCollections: Bool(true)}
	dropped, err = DroppedFieldsForVersion(listing, "3.2")
	require.NoError(t, err)
	assert.Equal(t, []string{"include_collections"}, fieldPaths(dropped))
	assert.NoError(t, CheckRequestForVersion(listing, "3.2"))
}

func TestCheckRequestForVersionUnsetAndZeroAreNotFlagged(t *testing.T) {
	for _, req := range []any{
		&CreateMediaBuyRequest{},
		CreateMediaBuyRequest{},
		guardedBuy(&Targeting{}),
		guardedBuy(map[string]any{}),
		guardedBuy(&Targeting{CollectionLists: []CollectionListRef{}, DaypartTargets: []DaypartTarget{{}}}),
		&CreateMediaBuyRequest{PushNotificationConfig: &PushNotificationConfig{URL: "https://hook.example"}},
		&ListProductsRequest{Criteria: &ProductDiscoveryCriteria{}},
		&ListProductsRequest{},
		(*CreateMediaBuyRequest)(nil),
	} {
		assert.NoError(t, CheckRequestForVersion(req, "3.2"), "%T", req)
		dropped, err := DroppedFieldsForVersion(req, "3.2")
		assert.NoError(t, err)
		assert.Empty(t, dropped)
	}
}

func TestCheckRequestForVersionRejectsOtherValues(t *testing.T) {
	for _, v := range []any{nil, "create_media_buy", 3, map[string]any{}, struct{}{}, &Targeting{}, make(chan int)} {
		assert.ErrorIs(t, CheckRequestForVersion(v, "3.2"), ErrUnknownRequestType, "%T", v)
	}
	// 3.3 and later is nil whatever the value is.
	assert.NoError(t, CheckRequestForVersion("anything", "3.3"))
}

func TestRequestGuardCoversEveryToolRequest(t *testing.T) {
	// Every generated tool request type is in the table, so a caller never gets
	// ErrUnknownRequestType for a request the SDK knows.
	byTool := map[string]reflect.Type{}
	for rt, tool := range requestGuardTools {
		assert.Equal(t, reflect.Struct, rt.Kind(), tool)
		if other, dup := byTool[tool]; dup {
			assert.Equal(t, other, rt, "tool %s has two request types", tool)
		}
		byTool[tool] = rt
	}
	for tool, fields := range requestGuardFields {
		assert.Contains(t, byTool, tool, "fields listed for a tool without a request type")
		for path, f := range fields {
			assert.Contains(t, []FieldClass{FieldDroppable, FieldRefused}, f.class, "%s %s", tool, path)
			assert.NotEmpty(t, requestGuardReasons[f.key], "%s %s has no reason", tool, path)
		}
	}
	for _, tool := range []string{"create_media_buy", "update_media_buy", "get_products", "sync_creatives", "build_creative", "buy_products"} {
		assert.NotEmpty(t, requestGuardFields[tool], tool)
	}
}

// withGuardTable runs fn with a synthetic request type in the guard table.
func withGuardTable[T any](t *testing.T, tool string, fields map[string]requestGuardField, fn func()) {
	t.Helper()
	rt := reflect.TypeFor[T]()
	requestGuardPathPrefixes() // build the real table first
	requestGuardTools[rt] = tool
	requestGuardFields[tool] = fields
	requestGuardPrefixOnce = sync.Once{}
	t.Cleanup(func() {
		delete(requestGuardTools, rt)
		delete(requestGuardFields, tool)
		requestGuardPrefixOnce = sync.Once{}
	})
	fn()
}

type walkerLeaf struct {
	Secret string `json:"secret,omitempty"`
	Other  string `json:"other,omitempty"`
}

type walkerRequest struct {
	Items     []walkerLeaf                 `json:"items,omitempty"`
	Matrix    [][]walkerLeaf               `json:"matrix,omitempty"`
	ByName    map[string]walkerLeaf        `json:"by_name,omitempty"`
	Nested    map[string]map[string][]any  `json:"nested,omitempty"`
	Ptr       *walkerLeaf                  `json:"ptr,omitempty"`
	Opt       Optional[walkerLeaf]         `json:"opt,omitzero"`
	Held      any                          `json:"held,omitempty"`
	Secret    *string                      `json:"secret,omitempty"`
	Deep      map[string]map[string]string `json:"deep,omitempty"`
	Unrelated string                       `json:"unrelated,omitempty"`
}

func TestRequestGuardWalkerReachesEveryShape(t *testing.T) {
	table := map[string]requestGuardField{
		"items[].secret":      {FieldRefused, "k"},
		"matrix[][].secret":   {FieldRefused, "k"},
		"by_name{}.secret":    {FieldRefused, "k"},
		"nested{}{}[].secret": {FieldRefused, "k"},
		"ptr.secret":          {FieldRefused, "k"},
		"opt.secret":          {FieldRefused, "k"},
		"held.secret":         {FieldRefused, "k"},
		"secret":              {FieldDroppable, "k"},
		"deep{}{}":            {FieldRefused, "k"},
	}
	withGuardTable[walkerRequest](t, "walker", table, func() {
		requestGuardReasons["k"] = "because"
		defer delete(requestGuardReasons, "k")
		leaf := walkerLeaf{Secret: "x"}
		quiet := walkerLeaf{Other: "y"}
		secret := "s"

		cases := map[string]struct {
			req  walkerRequest
			want []string
		}{
			"array":               {walkerRequest{Items: []walkerLeaf{quiet, leaf}}, []string{"items[].secret"}},
			"array array":         {walkerRequest{Matrix: [][]walkerLeaf{{quiet}, {quiet, leaf}}}, []string{"matrix[][].secret"}},
			"map value":           {walkerRequest{ByName: map[string]walkerLeaf{"a": quiet, "b": leaf}}, []string{"by_name{}.secret"}},
			"map map array":       {walkerRequest{Nested: map[string]map[string][]any{"a": {"b": {leaf}}}}, []string{"nested{}{}[].secret"}},
			"pointer":             {walkerRequest{Ptr: &leaf}, []string{"ptr.secret"}},
			"optional":            {walkerRequest{Opt: Some(leaf)}, []string{"opt.secret"}},
			"any struct":          {walkerRequest{Held: &leaf}, []string{"held.secret"}},
			"any map":             {walkerRequest{Held: map[string]any{"secret": "x"}}, []string{"held.secret"}},
			"top level":           {walkerRequest{Secret: &secret}, []string{"secret"}},
			"leaf value is a map": {walkerRequest{Deep: map[string]map[string]string{"a": {"b": "c"}}}, []string{"deep{}{}"}},
			"nothing set":         {walkerRequest{Items: []walkerLeaf{quiet}, Ptr: &quiet, Unrelated: "u"}, nil},
			"empty":               {walkerRequest{}, nil},
			"unset optional":      {walkerRequest{Opt: Optional[walkerLeaf]{}}, nil},
			"empty containers":    {walkerRequest{Items: []walkerLeaf{}, ByName: map[string]walkerLeaf{}}, nil},
		}
		for name, tc := range cases {
			t.Run(name, func(t *testing.T) {
				fields, _, err := requestFieldsNotInVersion(&tc.req, "3.2")
				require.NoError(t, err)
				assert.ElementsMatch(t, tc.want, fieldPaths(fields))
				for _, f := range fields {
					assert.Equal(t, "because", f.Reason)
				}
			})
		}
	})
}

func TestRequestGuardWalkerNullIsSet(t *testing.T) {
	withGuardTable[walkerRequest](t, "walker", map[string]requestGuardField{"held.secret": {FieldRefused, "k"}}, func() {
		fields, _, err := requestFieldsNotInVersion(&walkerRequest{Held: map[string]any{"secret": nil}}, "3.2")
		require.NoError(t, err)
		assert.Equal(t, []string{"held.secret"}, fieldPaths(fields), "an explicit null is on the wire")
	})
}

func TestRequestGuardTargetingDimension(t *testing.T) {
	assert.Equal(t, "collection_lists", targetingDimension("packages[].targeting_overlay.collection_lists"))
	assert.Equal(t, "daypart_targets", targetingDimension("packages[].targeting_overlay.daypart_targets[].start_time"))
	assert.Equal(t, "demographics", targetingDimension("targeting_overlay.demographics.gender"))
	assert.Equal(t, "", targetingDimension("push_notification_config.signing_profile"))
}

// --- seller side ---

func guardedSession(t *testing.T, cfg Config, calls *int32) *mcp.ClientSession {
	t.Helper()
	cfg.CreateMediaBuy = countingCreateMediaBuy(calls)
	cfg.GetProducts = func(context.Context, any, *GetProductsRequest) (*ProductsData, error) {
		atomic.AddInt32(calls, 1)
		return &ProductsData{Products: []Product{}}, nil
	}
	return newRegisteredSession(t, baseTestConfig(cfg))
}

func buyArgs(extra map[string]any) map[string]any {
	args := map[string]any{
		"idempotency_key": "4f6c1a0e-8d2b-4b7e-9c3a-2e5d7f1b0a96",
		"packages": []any{map[string]any{
			"product_id":        "p1",
			"targeting_overlay": map[string]any{"collection_lists": []any{map[string]any{"agent_url": "https://a.example", "list_id": "l"}}},
		}},
	}
	for k, v := range extra {
		args[k] = v
	}
	return args
}

func TestRegisterRefusesNewerFieldsForAThreeTwoPeerWhenAsked(t *testing.T) {
	for _, tc := range []struct {
		name   string
		pin    map[string]any
		served string
	}{
		{"unpinned: the seller serves its default", nil, "3.2"},
		{"pinned 3.2", map[string]any{"adcp_version": "3.2"}, "3.2"},
		{"pinned 3.3: it downshifts to the highest supported release", map[string]any{"adcp_version": "3.3"}, "3.2"},
		{"major only: the highest supported 3.x", map[string]any{"adcp_major_version": 3}, "3.2"},
		{"pinned 3.1", map[string]any{"adcp_version": "3.1"}, "3.1"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			var calls int32
			cs := guardedSession(t, Config{RefuseNewerFields: true}, &calls)
			wire := callSession(t, cs, "create_media_buy", buyArgs(tc.pin))

			e := adcpErrorOf(t, wire)
			assert.Equal(t, "UNSUPPORTED_FEATURE", e["code"])
			assert.Equal(t, "correctable", e["recovery"])
			assert.Equal(t, "packages[].targeting_overlay.collection_lists", e["field"])
			details, _ := e["details"].(map[string]any)
			assert.Equal(t, []any{"packages[].targeting_overlay.collection_lists"}, details["unsupported_fields"])
			assert.Equal(t, "collection_lists", details["unsupported_dimension"])
			assert.Equal(t, tc.served, details["adcp_version"])
			assert.NotEmpty(t, details["supported_versions"])
			assert.Zero(t, atomic.LoadInt32(&calls), "the handler must not run for a refused request")
		})
	}
}

func TestRegisterRefusesNewerFieldsAfterThePrincipalCheck(t *testing.T) {
	var calls int32
	cfg := baseTestConfig(Config{RequirePrincipal: true, RefuseNewerFields: true})
	cfg.CreateMediaBuy = countingCreateMediaBuy(&calls)

	anon := httpSession(t, cfg, "")
	e := adcpErrorOf(t, callSession(t, anon, "create_media_buy", buyArgs(nil)))
	assert.Equal(t, "AUTH_REQUIRED", e["code"], "an anonymous caller is refused for the missing principal, not the field")

	named := httpSession(t, cfg, "good-token")
	e = adcpErrorOf(t, callSession(t, named, "create_media_buy", buyArgs(nil)))
	assert.Equal(t, "UNSUPPORTED_FEATURE", e["code"])
	assert.Zero(t, atomic.LoadInt32(&calls))
}

func TestRegisterLeavesRequestsAloneByDefault(t *testing.T) {
	var calls int32
	cs := guardedSession(t, Config{}, &calls)
	wire := callSession(t, cs, "create_media_buy", buyArgs(nil))
	assert.Nil(t, wire["adcp_error"], "off by default: the seller ignores the field as before: %v", wire)
	assert.Equal(t, "mb-1", wire["media_buy_id"])
	assert.EqualValues(t, 1, atomic.LoadInt32(&calls))
}

func TestRegisterWithTheOptionLetsCleanAndDroppableRequestsThrough(t *testing.T) {
	var calls int32
	cs := guardedSession(t, Config{RefuseNewerFields: true}, &calls)

	clean := callSession(t, cs, "create_media_buy", map[string]any{
		"idempotency_key": "4f6c1a0e-8d2b-4b7e-9c3a-2e5d7f1b0a97",
		"packages":        []any{map[string]any{"product_id": "p1", "targeting_overlay": map[string]any{"geo_countries": []any{"DE"}}}},
	})
	assert.Nil(t, clean["adcp_error"], "%v", clean)

	droppable := callSession(t, cs, "create_media_buy", map[string]any{
		"idempotency_key": "4f6c1a0e-8d2b-4b7e-9c3a-2e5d7f1b0a98",
		"packages":        []any{map[string]any{"product_id": "p1", "targeting_overlay": map[string]any{"geo_value_labels": map[string]any{"DE": "Germany"}}}},
	})
	assert.Nil(t, droppable["adcp_error"], "a droppable field is ignored, not refused: %v", droppable)
	assert.EqualValues(t, 2, atomic.LoadInt32(&calls))

	// A tool without listed fields, and tools that are not requests, are untouched.
	products := callSession(t, cs, "get_products", map[string]any{"brief": "x"})
	assert.Nil(t, products["adcp_error"], "%v", products)
	caps := callSession(t, cs, "get_adcp_capabilities", map[string]any{})
	assert.Nil(t, caps["adcp_error"], "%v", caps)
}

func TestRegisterDoesNotRefuseWhenTheAgentServesThreeThree(t *testing.T) {
	var calls int32
	caps := &CapabilitiesData{
		SupportedProtocols: []string{"media_buy"},
		ADCP:               &ADCPVersion{MajorVersions: []int{3}, SupportedVersions: []string{"3.2", "3.3"}},
	}
	cs := guardedSession(t, Config{RefuseNewerFields: true, Capabilities: caps}, &calls)

	served := callSession(t, cs, "create_media_buy", buyArgs(map[string]any{"adcp_version": "3.3"}))
	assert.Nil(t, served["adcp_error"], "a 3.3 pin is served at 3.3, which defines the field: %v", served)
	assert.EqualValues(t, 1, atomic.LoadInt32(&calls))

	older := callSession(t, cs, "create_media_buy", buyArgs(map[string]any{
		"adcp_version": "3.2", "idempotency_key": "4f6c1a0e-8d2b-4b7e-9c3a-2e5d7f1b0a99"}))
	assert.Equal(t, "UNSUPPORTED_FEATURE", adcpErrorOf(t, older)["code"], "a 3.2 pin is still served at 3.2")
	assert.EqualValues(t, 1, atomic.LoadInt32(&calls))
}

func TestRegisterRefusalPassesThroughAMalformedRequest(t *testing.T) {
	var calls int32
	cs := guardedSession(t, Config{RefuseNewerFields: true}, &calls)
	// A version the agent cannot serve is not this guard's error to report.
	wire := callSession(t, cs, "create_media_buy", buyArgs(map[string]any{"adcp_version": "9.9"}))
	if e, ok := wire["adcp_error"].(map[string]any); ok {
		assert.NotEqual(t, "UNSUPPORTED_FEATURE", e["code"])
	}
}
