package adcp

import "encoding/json"

// Request types for AdCP tools are generated from JSON schemas in types_gen.go
// (e.g., GetProductsRequest, CreateMediaBuyRequest, SyncAccountsRequest).
//
// This file contains types the generator can't produce: EmptyInput (no schema)
// and nested item types that are inline objects in the schemas rather than $ref
// targets.

// EmptyInput is the input type for tools that accept no parameters (e.g. get_adcp_capabilities).
type EmptyInput struct{}

// ClearField returns a value that marshals as JSON null when stored in an
// `any` field with omitempty. Use it on TargetingInput dimensions to clear
// an inherited targeting dimension:
//
//	input.GeoCountries = adcp.ClearField()  // sends "geo_countries": null
//
// It is for fields that stay `any`. A new typed field uses [Optional]: write
// [Null] to send null. A field of a struct that carries a NullFields list can be
// named in that list instead (see NullFields); a field that holds ClearField()
// and is also in the list is sent as null once.
func ClearField() any {
	return (*struct{})(nil)
}

// Bool returns a pointer to v for optional boolean request fields.
func Bool(v bool) *bool {
	return &v
}

// Float64 returns a pointer to v for optional numeric fields where zero is meaningful.
func Float64(v float64) *float64 {
	return &v
}

// Ptr returns a pointer to v for optional typed fields.
func Ptr[T any](v T) *T {
	return &v
}

// CreativeAssignment assigns an existing creative to a package.
type CreativeAssignment struct {
	CreativeID       string         `json:"creative_id"`
	Weight           *float64       `json:"weight,omitempty"`
	RotationMode     string         `json:"rotation_mode,omitempty"`
	GroupID          string         `json:"group_id,omitempty"`
	SequencePosition *int           `json:"sequence_position,omitempty"`
	PlacementRefs    []PlacementRef `json:"placement_refs,omitempty"`
	PlacementIDs     []string       `json:"placement_ids,omitempty"`
	Extra            map[string]any `json:"-"`
}

// SyncCreativeAssignment assigns a synced creative to an existing package.
type SyncCreativeAssignment struct {
	CreativeID   string   `json:"creative_id"`
	PackageID    string   `json:"package_id"`
	Weight       *float64 `json:"weight,omitempty"`
	PlacementIDs []string `json:"placement_ids,omitempty"`
}

// MarshalJSON preserves schema-allowed vendor fields while keeping typed fields
// authoritative when keys collide.
func (a CreativeAssignment) MarshalJSON() ([]byte, error) {
	out := make(map[string]any, len(a.Extra)+7)
	for k, v := range a.Extra {
		if isCreativeAssignmentField(k) {
			continue
		}
		out[k] = v
	}
	out["creative_id"] = a.CreativeID
	if a.Weight != nil {
		out["weight"] = *a.Weight
	}
	if a.RotationMode != "" {
		out["rotation_mode"] = a.RotationMode
	}
	if a.GroupID != "" {
		out["group_id"] = a.GroupID
	}
	if a.SequencePosition != nil {
		out["sequence_position"] = *a.SequencePosition
	}
	if len(a.PlacementRefs) > 0 {
		out["placement_refs"] = a.PlacementRefs
	}
	if len(a.PlacementIDs) > 0 {
		out["placement_ids"] = a.PlacementIDs
	}
	return json.Marshal(out)
}

// UnmarshalJSON captures schema-allowed vendor fields so agents can round-trip
// platform-specific assignment metadata.
func (a *CreativeAssignment) UnmarshalJSON(data []byte) error {
	var raw map[string]json.RawMessage
	if err := json.Unmarshal(data, &raw); err != nil {
		return err
	}
	if raw == nil {
		return nil
	}
	if v, ok := raw["creative_id"]; ok {
		if err := json.Unmarshal(v, &a.CreativeID); err != nil {
			return err
		}
		delete(raw, "creative_id")
	}
	if v, ok := raw["weight"]; ok {
		var weight float64
		if err := json.Unmarshal(v, &weight); err != nil {
			return err
		}
		a.Weight = &weight
		delete(raw, "weight")
	}
	if v, ok := raw["rotation_mode"]; ok {
		if err := json.Unmarshal(v, &a.RotationMode); err != nil {
			return err
		}
		delete(raw, "rotation_mode")
	}
	if v, ok := raw["group_id"]; ok {
		if err := json.Unmarshal(v, &a.GroupID); err != nil {
			return err
		}
		delete(raw, "group_id")
	}
	if v, ok := raw["sequence_position"]; ok {
		var position int
		if err := json.Unmarshal(v, &position); err != nil {
			return err
		}
		a.SequencePosition = &position
		delete(raw, "sequence_position")
	}
	if v, ok := raw["placement_refs"]; ok {
		if err := json.Unmarshal(v, &a.PlacementRefs); err != nil {
			return err
		}
		delete(raw, "placement_refs")
	}
	if v, ok := raw["placement_ids"]; ok {
		if err := json.Unmarshal(v, &a.PlacementIDs); err != nil {
			return err
		}
		delete(raw, "placement_ids")
	}
	if len(raw) == 0 {
		a.Extra = nil
		return nil
	}
	a.Extra = make(map[string]any, len(raw))
	for k, v := range raw {
		var value any
		if err := json.Unmarshal(v, &value); err != nil {
			return err
		}
		a.Extra[k] = value
	}
	return nil
}

func isCreativeAssignmentField(key string) bool {
	switch key {
	case "creative_id", "weight", "rotation_mode", "group_id", "sequence_position", "placement_refs", "placement_ids":
		return true
	default:
		return false
	}
}

// --- Nested item types (inline objects in schemas, no $ref) ---

// AccountInput is a single account in a sync_accounts request.
type AccountInput struct {
	// Account is the settings-update key shape: an entry carrying an
	// AccountRef targets an existing account instead of provisioning one
	// from the flat Brand/Operator/Billing fields (exactly one key shape
	// per entry — see sync-accounts-request.json).
	Account      *AccountReference `json:"account,omitempty"`
	Brand        *BrandReference   `json:"brand,omitempty"`
	Operator     string            `json:"operator,omitempty"`
	Billing      string            `json:"billing,omitempty"`
	PaymentTerms string            `json:"payment_terms,omitempty"`
	AccountID    string            `json:"account_id,omitempty"`
	Sandbox      bool              `json:"sandbox,omitempty"`
}

// GovernanceAccountInput is a single account in a sync_governance request.
//
// Brand and Operator are deprecated and never sent as keys of their own: the
// schema's accounts item is closed and holds the account key in Account.
// MarshalJSON maps them into Account for a caller that sets only them, and
// UnmarshalJSON still reads them from an older payload's top-level keys.
type GovernanceAccountInput struct {
	// Account is required on the wire and is always encoded; a nil Account
	// encodes as null, which the schema rejects. When Account is nil and the
	// deprecated Brand or Operator is set, MarshalJSON encodes them as the
	// account's brand and operator, the same natural key.
	Account *GovernanceAccount `json:"account"`
	// Brand is not a property of the accounts item and is never sent. It is
	// still read from an older payload's top-level brand; Account is not
	// mirrored into it.
	//
	// Deprecated: the schema has no such key; it is not sent (still read from
	// older payloads). Use Account.Brand. Will be removed in the next major
	// version.
	Brand *BrandReference `json:"-"`
	// Operator is not a property of the accounts item and is never sent. It is
	// still read from an older payload's top-level operator; Account is not
	// mirrored into it.
	//
	// Deprecated: the schema has no such key; it is not sent (still read from
	// older payloads). Use Account.Operator. Will be removed in the next major
	// version.
	Operator         string            `json:"-"`
	GovernanceAgents []GovernanceAgent `json:"governance_agents,omitempty"`
}

// MarshalJSON always encodes account. A caller that sets only the deprecated
// Brand or Operator gets them as the account's brand and operator, which is
// what the schema's account key means; an Account that is set wins.
func (a GovernanceAccountInput) MarshalJSON() ([]byte, error) {
	type governanceAccountInput GovernanceAccountInput
	if a.Account == nil && (a.Brand != nil || a.Operator != "") {
		a.Account = &GovernanceAccount{Brand: a.Brand, Operator: a.Operator}
	}

	return json.Marshal(governanceAccountInput(a))
}

// UnmarshalJSON decodes the item and fills the deprecated Brand and Operator
// from legacy top-level brand and operator keys when present, as before they
// left the wire. Account decodes as is and is not copied into them.
func (a *GovernanceAccountInput) UnmarshalJSON(data []byte) error {
	type governanceAccountInput GovernanceAccountInput
	var d governanceAccountInput
	if err := json.Unmarshal(data, &d); err != nil {
		return err
	}
	var legacy struct {
		Brand    *BrandReference `json:"brand"`
		Operator string          `json:"operator"`
	}
	if err := json.Unmarshal(data, &legacy); err != nil {
		return err
	}
	d.Brand, d.Operator = legacy.Brand, legacy.Operator
	*a = GovernanceAccountInput(d)

	return nil
}

// CreativeInput is a single creative in a sync_creatives request.
type CreativeInput struct {
	CreativeID string         `json:"creative_id"`
	RevisionID string         `json:"revision_id,omitempty"`
	FormatID   *FormatRef     `json:"format_id,omitempty"`
	Name       string         `json:"name,omitempty"`
	Assets     map[string]any `json:"assets,omitempty"`
	// Localization is the sync-only materialized-localization mutation
	// (core/creative-localization.json), kept as `any` — the same shaping
	// as CreativeCapabilities.Localization in types.go: the nested
	// variant graph stays with the generated-types pipeline. The field
	// has three states on the wire: an object transactionally replaces
	// the source assets and the complete locale set; omission preserves
	// the existing localization only when the top-level source assets
	// are unchanged; and an explicit null removes the localization.
	// Because encoding/json would decode null to nil — indistinguishable
	// from omission — UnmarshalJSON decodes an explicit null to the
	// ClearField() sentinel instead: test `in.Localization ==
	// ClearField()` to detect a removal request, and note the sentinel
	// re-encodes as null. The schema requires receivers to advertise
	// creative.localization in get_adcp_capabilities before accepting
	// this field, so a typed SyncCreatives hook should reject an item
	// that carries localization unless it advertises that capability.
	Localization any `json:"localization,omitempty"`
}

// UnmarshalJSON decodes a CreativeInput, preserving the three-state
// semantics of the localization field: encoding/json alone would lose
// an explicit `"localization": null` (it decodes to a nil `any`, the
// same as omission), so a present-and-null localization is decoded to
// the ClearField() sentinel, which re-encodes as null.
func (c *CreativeInput) UnmarshalJSON(data []byte) error {
	type Alias CreativeInput
	aux := &struct{ *Alias }{Alias: (*Alias)(c)}
	if err := json.Unmarshal(data, &aux); err != nil {
		return err
	}
	var raw map[string]json.RawMessage
	if err := json.Unmarshal(data, &raw); err != nil {
		return err
	}
	if v, ok := raw["localization"]; ok && string(v) == "null" {
		c.Localization = ClearField()
	}
	return nil
}

// CreativeFilters contains filters for list_creatives.
type CreativeFilters struct {
	CreativeIDs []string    `json:"creative_ids,omitempty"`
	FormatIDs   []FormatRef `json:"format_ids,omitempty"`
}

// CatalogInput is a single catalog in a sync_catalogs request.
type CatalogInput struct {
	CatalogID string           `json:"catalog_id"`
	Items     []map[string]any `json:"items,omitempty"`
}

// EventSourceInput is a single event source.
type EventSourceInput struct {
	EventSourceID string `json:"event_source_id"`
	Archived      *bool  `json:"archived,omitempty"`
}

// DestinationInput is a single destination in an activate_signal request.
type DestinationInput struct {
	Type           string                     `json:"type"`
	Platform       string                     `json:"platform,omitempty"`
	AgentURL       string                     `json:"agent_url,omitempty"`
	Account        string                     `json:"account,omitempty"`
	DeliveryMethod *DestinationDeliveryMethod `json:"delivery_method,omitempty"`
}

// SignalFilters contains optional filters for get_signals.
type SignalFilters struct {
	MaxCPM                float64  `json:"max_cpm,omitempty"`
	MinCoveragePercentage float64  `json:"min_coverage_percentage,omitempty"`
	CatalogTypes          []string `json:"catalog_types,omitempty"`
	DataProviders         []string `json:"data_providers,omitempty"`
	// MaxPercent excludes signals whose percent_of_media pricing options all
	// exceed it (0-100). It is a pointer so an explicit 0 is sent.
	MaxPercent *float64 `json:"max_percent,omitempty"`
	// Ext holds vendor-namespaced filter criteria. Treat it as untrusted input.
	Ext any `json:"ext,omitempty"`
}
