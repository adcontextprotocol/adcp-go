// Package adcp provides helpers for building AdCP MCP servers in Go.
//
// Generated enum aliases preserve unknown wire values for forward-compatible
// JSON decoding. Use helpers such as KnownMediaBuyStatusValues,
// IsKnownMediaBuyStatus, and ParseMediaBuyStatus when a handler needs strict
// validation against the current schema values.
package adcp

import "encoding/json"

// CapabilitiesData is the typed get_adcp_capabilities response. Per the 3.0
// schema, adcp (with idempotency) and supported_protocols are required; all
// other blocks are optional and set only when the relevant protocol is
// supported.
type CapabilitiesData struct {
	AdcpVersion             string                         `json:"adcp_version,omitempty"`
	AdcpMajorVersion        int                            `json:"adcp_major_version,omitempty"`
	ContextID               string                         `json:"context_id,omitempty"`
	TaskID                  string                         `json:"task_id,omitempty"`
	Status                  string                         `json:"status"`
	Message                 string                         `json:"message,omitempty"`
	Timestamp               string                         `json:"timestamp,omitempty"`
	Replayed                *bool                          `json:"replayed,omitempty"`
	AdcpError               AdcpError                      `json:"adcp_error,omitempty"`
	PushNotificationConfig  *PushNotificationConfig        `json:"push_notification_config,omitempty"`
	GovernanceContext       string                         `json:"governance_context,omitempty"`
	Payload                 map[string]any                 `json:"payload,omitempty"`
	ADCP                    *ADCPVersion                   `json:"adcp"`
	SupportedProtocols      []string                       `json:"supported_protocols"`
	Account                 *AccountCapabilities           `json:"account,omitempty"`
	MediaBuy                *MediaBuyCapabilities          `json:"media_buy,omitempty"`
	Signals                 *SignalsCapabilities           `json:"signals,omitempty"`
	Governance              *GovernanceCapabilities        `json:"governance,omitempty"`
	SponsoredIntelligence   *SICapabilities                `json:"sponsored_intelligence,omitempty"`
	Brand                   *BrandCapabilities             `json:"brand,omitempty"`
	Creative                *CreativeCapabilities          `json:"creative,omitempty"`
	RequestSigning          *RequestSigningCapabilities    `json:"request_signing,omitempty"`
	WebhookSigning          *WebhookSigningCapabilities    `json:"webhook_signing,omitempty"`
	Identity                *IdentityCapabilities          `json:"identity,omitempty"`
	Measurement             any                            `json:"measurement,omitempty"`
	MeasurementGateway      any                            `json:"measurement_gateway,omitempty"`
	OAuth                   any                            `json:"oauth,omitempty"`
	ComplianceTesting       *ComplianceTestingCapabilities `json:"compliance_testing,omitempty"`
	Specialisms             []string                       `json:"specialisms,omitempty"`
	ExtensionsSupported     []string                       `json:"extensions_supported,omitempty"`
	ExperimentalFeatures    []string                       `json:"experimental_features,omitempty"`
	WholesaleFeedVersioning *WholesaleFeedVersioningCaps   `json:"wholesale_feed_versioning,omitempty"`
	LastUpdated             string                         `json:"last_updated,omitempty"`
	Errors                  []AdcpError                    `json:"errors,omitempty"`
	Context                 any                            `json:"context,omitempty"`
	Ext                     any                            `json:"ext,omitempty"`
	WholesaleFeedWebhooks   *WholesaleFeedWebhooksCaps     `json:"wholesale_feed_webhooks,omitempty"`
	BusinessCalendars       []BusinessCalendar             `json:"business_calendars,omitempty"`
	SecurityProfiles        []string                       `json:"security_profiles,omitempty"`
}

type ADCPVersion struct {
	MajorVersions         []int           `json:"major_versions"`
	SupportedVersions     []string        `json:"supported_versions,omitempty"`
	BuildVersion          string          `json:"build_version,omitempty"`
	Idempotency           IdempotencyCaps `json:"idempotency"`
	CapabilityChanges     any             `json:"capability_changes,omitempty"`
	GovernanceEnforcement any             `json:"governance_enforcement,omitempty"`
	Attestations          any             `json:"attestations,omitempty"`
	Principal             any             `json:"principal,omitempty"`
}

// IdempotencyCaps declares the seller's replay window for idempotency_key.
// Minimum 3600 (1h); recommended 86400 (24h); maximum 604800 (7d).
type IdempotencyCaps struct {
	Supported          bool  `json:"supported"`
	ReplayTTLSeconds   int   `json:"replay_ttl_seconds,omitempty"`
	InFlightMaxSeconds *int  `json:"in_flight_max_seconds,omitempty"`
	AccountIDIsOpaque  *bool `json:"account_id_is_opaque,omitempty"`
}

// AccountCapabilities describes how accounts are established and billed.
// supported_billing is required when present.
type AccountCapabilities struct {
	RequireOperatorAuth           *bool            `json:"require_operator_auth,omitempty"`
	AuthorizationEndpoint         string           `json:"authorization_endpoint,omitempty"`
	SupportedBilling              []string         `json:"supported_billing"`
	RequiredForProducts           *bool            `json:"required_for_products,omitempty"`
	AccountFinancials             *bool            `json:"account_financials,omitempty"`
	Sandbox                       *bool            `json:"sandbox,omitempty"`
	SupportedAccountCurrencyModes []string         `json:"supported_account_currency_modes,omitempty"`
	Timezone                      any              `json:"timezone,omitempty"`
	Notifications                 any              `json:"notifications,omitempty"`
	ChangeFeed                    any              `json:"change_feed,omitempty"`
	IdentityUpdates               any              `json:"identity_updates,omitempty"`
	AgentOnboarding               *AgentOnboarding `json:"agent_onboarding,omitempty"`
	// StableAccountID is deprecated since 3.3.0.
	StableAccountID *bool `json:"stable_account_id,omitempty"`
}

// MediaBuyCapabilities is the media_buy protocol capability block.
type MediaBuyCapabilities struct {
	AcceptancePolicyDiscovery    any                                   `json:"acceptance_policy_discovery,omitempty"`
	SupportedPricingModels       []string                              `json:"supported_pricing_models,omitempty"`
	BuyingModes                  []string                              `json:"buying_modes,omitempty"`
	AnonymousDiscovery           *bool                                 `json:"anonymous_discovery,omitempty"`
	MeasurementTermsAcceptance   *bool                                 `json:"measurement_terms_acceptance,omitempty"`
	AvailabilityHorizon          *bool                                 `json:"availability_horizon,omitempty"`
	LifecycleTools               []string                              `json:"lifecycle_tools,omitempty"`
	ProposalRefinement           *RefinementCapability                 `json:"proposal_refinement,omitempty"`
	ReportingDeliveryMethods     []string                              `json:"reporting_delivery_methods,omitempty"`
	PerformanceFeedback          any                                   `json:"performance_feedback,omitempty"`
	OfflineDeliveryProtocols     []string                              `json:"offline_delivery_protocols,omitempty"`
	SupportsProposals            *bool                                 `json:"supports_proposals,omitempty"`
	OutcomeTarget                *bool                                 `json:"outcome_target,omitempty"`
	GovernanceAware              *bool                                 `json:"governance_aware,omitempty"`
	PropagationSurfaces          []string                              `json:"propagation_surfaces,omitempty"`
	CreativeApprovalMode         string                                `json:"creative_approval_mode,omitempty"`
	SupportedIndicatorTypes      []string                              `json:"supported_indicator_types,omitempty"`
	RelationshipNotifications    any                                   `json:"relationship_notifications,omitempty"`
	Features                     map[string]any                        `json:"features,omitempty"`
	Execution                    *MediaBuyExecution                    `json:"execution,omitempty"`
	AudienceEvidence             any                                   `json:"audience_evidence,omitempty"`
	RightsAttestations           any                                   `json:"rights_attestations,omitempty"`
	AudienceTargeting            *AudienceTargetingCaps                `json:"audience_targeting,omitempty"`
	SupportedOptimizationMetrics []string                              `json:"supported_optimization_metrics,omitempty"`
	VendorMetricOptimization     *MediaBuyVendorMetricOptimizationCaps `json:"vendor_metric_optimization,omitempty"`
	ConversionTracking           *ConversionTrackingCaps               `json:"conversion_tracking,omitempty"`
	FrequencyCapping             *FrequencyCappingCaps                 `json:"frequency_capping,omitempty"`
	AggregateFrequencyCapping    *MediaBuyFrequencyCapCapability       `json:"aggregate_frequency_capping,omitempty"`
	BudgetCapping                any                                   `json:"budget_capping,omitempty"`
	ContentStandards             *ContentStandardsCaps                 `json:"content_standards,omitempty"`
	Portfolio                    *PortfolioCaps                        `json:"portfolio,omitempty"`
	ReportingDelivery            any                                   `json:"reporting_delivery,omitempty"`
	EventSourceArchive           *bool                                 `json:"event_source_archive,omitempty"`
	IssueReporting               *bool                                 `json:"issue_reporting,omitempty"`
	SupportsExclusiveProductIDs  *bool                                 `json:"supports_exclusive_product_ids,omitempty"`
	SupportedDeliveryTypes       []DeliveryType                        `json:"supported_delivery_types,omitempty"`
	SupportedMatchKeys           []MatchKey                            `json:"supported_match_keys,omitempty"`
}

type MediaBuyVendorMetricOptimizationCaps struct {
	SupportedTargets []string `json:"supported_targets,omitempty"`
}

type FrequencyCappingCaps struct {
	SupportedPerUnits    []string `json:"supported_per_units,omitempty"`
	SupportedWindowUnits []string `json:"supported_window_units,omitempty"`
}

// MediaBuyExecution describes technical execution capabilities for media buying.
type MediaBuyExecution struct {
	TrustedMatch    *TrustedMatchCaps  `json:"trusted_match,omitempty"`
	AxeIntegrations []string           `json:"axe_integrations,omitempty"`
	CreativeSpecs   *CreativeSpecsCaps `json:"creative_specs,omitempty"`
	Targeting       *TargetingCaps     `json:"targeting,omitempty"`
}

type TrustedMatchCaps struct {
	Surfaces []string `json:"surfaces,omitempty"`
}

type CreativeSpecsCaps struct {
	VASTVersions                []string `json:"vast_versions,omitempty"`
	MacroResolutionCapabilities []any    `json:"macro_resolution_capabilities,omitempty"`
	MRAIDVersions               []string `json:"mraid_versions,omitempty"`
	VPAID                       *bool    `json:"vpaid,omitempty"`
	SIMID                       *bool    `json:"simid,omitempty"`
	VASTValidation              string   `json:"vast_validation,omitempty"`
}

// TargetingCaps declares which targeting dimensions the seller honors. Presence
// of a boolean/object indicates support; buyers can then send matching fields
// in targeting_overlay.
type TargetingCaps struct {
	GeoCountries          *bool               `json:"geo_countries,omitempty"`
	GeoRegions            *bool               `json:"geo_regions,omitempty"`
	GeoRegionsExclude     any                 `json:"geo_regions_exclude,omitempty"`
	GeoMetros             *GeoMetrosCaps      `json:"geo_metros,omitempty"`
	GeoPostalAreas        *GeoPostalAreasCaps `json:"geo_postal_areas,omitempty"`
	GeoPlaces             any                 `json:"geo_places,omitempty"`
	GeoProximity          *GeoProximityCaps   `json:"geo_proximity,omitempty"`
	AgeRestriction        *AgeRestrictionCaps `json:"age_restriction,omitempty"`
	Demographics          any                 `json:"demographics,omitempty"`
	Language              *bool               `json:"language,omitempty"`
	KeywordTargets        *KeywordMatchCaps   `json:"keyword_targets,omitempty"`
	NegativeKeywords      *KeywordMatchCaps   `json:"negative_keywords,omitempty"`
	PlacementSelection    *bool               `json:"placement_selection,omitempty"`
	PropertyList          *bool               `json:"property_list,omitempty"`
	PropertyListExclude   *bool               `json:"property_list_exclude,omitempty"`
	CollectionList        *bool               `json:"collection_list,omitempty"`
	CollectionListExclude *bool               `json:"collection_list_exclude,omitempty"`
}

type GeoMetrosCaps struct {
	NielsenDMA    *bool `json:"nielsen_dma,omitempty"`
	UKITL1        *bool `json:"uk_itl1,omitempty"`
	UKITL2        *bool `json:"uk_itl2,omitempty"`
	EurostatNUTS2 *bool `json:"eurostat_nuts2,omitempty"`
}

type GeoPostalAreasCaps struct {
	// Native support keyed by ISO 3166-1 alpha-2 country, each listing the
	// country-local postal systems the seller honors.
	US []string `json:"US,omitempty"`
	GB []string `json:"GB,omitempty"`
	CA []string `json:"CA,omitempty"`
	DE []string `json:"DE,omitempty"`
	CH []string `json:"CH,omitempty"`
	AT []string `json:"AT,omitempty"`
	FR []string `json:"FR,omitempty"`
	AU []string `json:"AU,omitempty"`
	BR []string `json:"BR,omitempty"`
	IN []string `json:"IN,omitempty"`
	ZA []string `json:"ZA,omitempty"`
	// Deprecated country-fused boolean aliases retained for migration.
	USZip         *bool `json:"us_zip,omitempty"`
	USZipPlusFour *bool `json:"us_zip_plus_four,omitempty"`
	GBOutward     *bool `json:"gb_outward,omitempty"`
	GBFull        *bool `json:"gb_full,omitempty"`
	CAFSA         *bool `json:"ca_fsa,omitempty"`
	CAFull        *bool `json:"ca_full,omitempty"`
	DEPLZ         *bool `json:"de_plz,omitempty"`
	FRCodePostal  *bool `json:"fr_code_postal,omitempty"`
	AUPostcode    *bool `json:"au_postcode,omitempty"`
	CHPLZ         *bool `json:"ch_plz,omitempty"`
	ATPLZ         *bool `json:"at_plz,omitempty"`
}

type GeoProximityCaps struct {
	Radius         *bool    `json:"radius,omitempty"`
	TravelTime     *bool    `json:"travel_time,omitempty"`
	Geometry       *bool    `json:"geometry,omitempty"`
	TransportModes []string `json:"transport_modes,omitempty"`
}

type AgeRestrictionCaps struct {
	Supported           *bool    `json:"supported,omitempty"`
	VerificationMethods []string `json:"verification_methods,omitempty"`
}

// KeywordMatchCaps declares which match types a seller honors for keyword or
// negative-keyword targeting. supported_match_types is required when present.
type KeywordMatchCaps struct {
	SupportedMatchTypes []string `json:"supported_match_types"`
}

// AudienceTargetingCaps describes audience matching capabilities.
// supported_identifier_types and minimum_audience_size are required only when
// the seller accepts inline member push (3.3); a seller that takes datasets
// alone leaves them out. Both have a lower bound of 1 in every bundle, so the
// omitempty a zero value now gets only drops what no bundle accepted: a null
// list, an empty list and a minimum of 0.
type AudienceTargetingCaps struct {
	SupportedIdentifierTypes   []string              `json:"supported_identifier_types,omitempty"`
	SupportsPlatformCustomerID *bool                 `json:"supports_platform_customer_id,omitempty"`
	SupportedUIDTypes          []string              `json:"supported_uid_types,omitempty"`
	MinimumAudienceSize        int                   `json:"minimum_audience_size,omitempty"`
	SupportedActivationMethods []string              `json:"supported_activation_methods,omitempty"`
	MatchingLatencyHours       *MatchingLatencyRange `json:"matching_latency_hours,omitempty"`
}

type MatchingLatencyRange struct {
	Min *int `json:"min,omitempty"`
	Max *int `json:"max,omitempty"`
}

// ConversionTrackingCaps describes seller-level conversion event capabilities.
// AttributionWindows (plural) lists window options a buyer can choose from —
// distinct from the singular AttributionWindow in core/attribution-window.json
// used on an optimization goal.
type ConversionTrackingCaps struct {
	MultiSourceEventDedup      *bool                     `json:"multi_source_event_dedup,omitempty"`
	PerCreativeAttribution     *bool                     `json:"per_creative_attribution,omitempty"`
	SupportedEventTypes        []string                  `json:"supported_event_types,omitempty"`
	SupportedTargets           []string                  `json:"supported_targets,omitempty"`
	SupportedUIDTypes          []string                  `json:"supported_uid_types,omitempty"`
	SupportedHashedIdentifiers []string                  `json:"supported_hashed_identifiers,omitempty"`
	SupportedActionSources     []string                  `json:"supported_action_sources,omitempty"`
	AttributionWindows         []AttributionWindowOption `json:"attribution_windows,omitempty"`
}

// AttributionWindowOption describes one attribution-window configuration a
// buyer can pick. post_click is required when present.
type AttributionWindowOption struct {
	EventType string     `json:"event_type,omitempty"`
	PostClick []Duration `json:"post_click"`
	PostView  []Duration `json:"post_view,omitempty"`
}

// AttributionWindow is the singular attribution config applied to a specific
// optimization goal or delivery response. Mirrors core/attribution-window.json
// and is distinct from AttributionWindowOption (plural capability options).
type AttributionWindow struct {
	PostClick *Duration `json:"post_click,omitempty"`
	PostView  *Duration `json:"post_view,omitempty"`
	Model     string    `json:"model"`
}

// ContentStandardsCaps describes content-standards evaluation and delivery.
type ContentStandardsCaps struct {
	SupportsLocalEvaluation *bool    `json:"supports_local_evaluation,omitempty"`
	SupportedChannels       []string `json:"supported_channels,omitempty"`
	SupportsWebhookDelivery *bool    `json:"supports_webhook_delivery,omitempty"`
}

// PortfolioCaps describes the seller's inventory portfolio.
// publisher_domains is required when present.
type PortfolioCaps struct {
	PublisherDomains         []string `json:"publisher_domains"`
	PrimaryChannels          []string `json:"primary_channels,omitempty"`
	PrimaryCountries         []string `json:"primary_countries,omitempty"`
	Description              string   `json:"description,omitempty"`
	AdvertisingPolicies      string   `json:"advertising_policies,omitempty"`
	PublisherDomainsComplete *bool    `json:"publisher_domains_complete,omitempty"`
}

// SignalsCapabilities is the signals protocol capability block.
type SignalsCapabilities struct {
	DataProviderDomains         []string               `json:"data_provider_domains,omitempty"`
	DiscoveryModes              []string               `json:"discovery_modes,omitempty"`
	AnonymousDiscovery          *bool                  `json:"anonymous_discovery,omitempty"`
	Features                    map[string]bool        `json:"features,omitempty"`
	DataProviderDomainsComplete *bool                  `json:"data_provider_domains_complete,omitempty"`
	DeliveryMethods             []SignalDeliveryMethod `json:"delivery_methods,omitempty"`
}

// GovernanceCapabilities is the governance protocol capability block.
type GovernanceCapabilities struct {
	RuntimeAttestations   any                 `json:"runtime_attestations,omitempty"`
	PropertyFeatures      []GovernanceFeature `json:"property_features,omitempty"`
	CreativeFeatures      []GovernanceFeature `json:"creative_features,omitempty"`
	AggregationWindowDays int                 `json:"aggregation_window_days,omitempty"`
	SupportsBudgetPeriods *bool               `json:"supports_budget_periods,omitempty"`
}

// GovernanceFeature describes a score/rating/certification the agent provides.
type GovernanceFeature struct {
	FeatureID      string        `json:"feature_id"`
	Type           string        `json:"type"`
	Range          *FeatureRange `json:"range,omitempty"`
	Categories     []string      `json:"categories,omitempty"`
	Description    string        `json:"description,omitempty"`
	MethodologyURL string        `json:"methodology_url,omitempty"`
}

// CheckGovernanceCondition is a typed condition item returned by
// check_governance. RequiredValue is intentionally dynamic because a condition
// can require any JSON literal or object. HasRequiredValue distinguishes an
// absent advisory value from an explicit required_value, including JSON null.
type CheckGovernanceCondition struct {
	Field string `json:"field"`
	// RequiredValue is emitted only when HasRequiredValue is true. Decode
	// numeric JSON values as float64, following encoding/json's any behavior.
	RequiredValue any `json:"-"`
	// HasRequiredValue distinguishes absent required_value from explicit
	// required_value, including JSON null. Set it true whenever RequiredValue
	// should be present on the wire.
	HasRequiredValue bool   `json:"-"`
	Reason           string `json:"reason"`
}

type checkGovernanceConditionJSON struct {
	Field         string           `json:"field"`
	RequiredValue *json.RawMessage `json:"required_value,omitempty"`
	Reason        string           `json:"reason"`
}

func (c CheckGovernanceCondition) MarshalJSON() ([]byte, error) {
	var requiredValue *json.RawMessage
	if c.HasRequiredValue {
		rawBytes, err := json.Marshal(c.RequiredValue)
		if err != nil {
			return nil, err
		}
		raw := json.RawMessage(rawBytes)
		requiredValue = &raw
	}
	return json.Marshal(checkGovernanceConditionJSON{
		Field:         c.Field,
		RequiredValue: requiredValue,
		Reason:        c.Reason,
	})
}

func (c *CheckGovernanceCondition) UnmarshalJSON(data []byte) error {
	var raw map[string]json.RawMessage
	if err := json.Unmarshal(data, &raw); err != nil {
		return err
	}
	var decoded checkGovernanceConditionJSON
	if err := json.Unmarshal(data, &decoded); err != nil {
		return err
	}
	c.Field = decoded.Field
	c.Reason = decoded.Reason
	c.RequiredValue = nil
	c.HasRequiredValue = false
	if requiredValue, ok := raw["required_value"]; ok {
		c.HasRequiredValue = true
		if err := json.Unmarshal(requiredValue, &c.RequiredValue); err != nil {
			return err
		}
	}
	return nil
}

type FeatureRange struct {
	Min float64 `json:"min"`
	Max float64 `json:"max"`
}

// SICapabilities is the sponsored_intelligence protocol capability block.
// Callers declaring this block MUST populate Endpoint.Transports and
// Capabilities — the schema requires both, and a nil/empty value will fail
// upstream validation.
type SICapabilities struct {
	Endpoint     SIEndpoint     `json:"endpoint"`
	Capabilities map[string]any `json:"capabilities"`
	BrandURL     string         `json:"brand_url,omitempty"`
}

type SIEndpoint struct {
	Transports []SITransport `json:"transports"`
	Preferred  string        `json:"preferred,omitempty"`
}

type SITransport struct {
	Type string `json:"type"`
	URL  string `json:"url"`
}

// BrandCapabilities is the brand protocol capability block.
type BrandCapabilities struct {
	Rights              *bool    `json:"rights,omitempty"`
	RightTypes          []string `json:"right_types,omitempty"`
	AvailableUses       []string `json:"available_uses,omitempty"`
	GenerationProviders []string `json:"generation_providers,omitempty"`
	Description         string   `json:"description,omitempty"`
}

// CreativeCapabilities is the creative protocol capability block.
type CreativeCapabilities struct {
	SupportsCompliance                *bool                     `json:"supports_compliance,omitempty"`
	HasCreativeLibrary                *bool                     `json:"has_creative_library,omitempty"`
	SupportsRevisions                 *bool                     `json:"supports_revisions,omitempty"`
	SupportsGeneration                *bool                     `json:"supports_generation,omitempty"`
	SupportsTransformation            *bool                     `json:"supports_transformation,omitempty"`
	RepresentationResolution          any                       `json:"representation_resolution,omitempty"`
	SupportsTransformers              *bool                     `json:"supports_transformers,omitempty"`
	SupportsRefinement                *bool                     `json:"supports_refinement,omitempty"`
	SupportsEvaluator                 *bool                     `json:"supports_evaluator,omitempty"`
	SupportsSpendControls             *bool                     `json:"supports_spend_controls,omitempty"`
	RefinableRetentionSeconds         *int                      `json:"refinable_retention_seconds,omitempty"`
	Multiplicity                      *CreativeMultiplicityCaps `json:"multiplicity,omitempty"`
	SupportedFormats                  []CreativeSupportedFormat `json:"supported_formats,omitempty"`
	Preview                           any                       `json:"preview,omitempty"`
	Localization                      any                       `json:"localization,omitempty"`
	BillsThroughAdcp                  *bool                     `json:"bills_through_adcp,omitempty"`
	CanonicalCatalogVersion           string                    `json:"canonical_catalog_version,omitempty"`
	StableCreativeIDs                 *bool                     `json:"stable_creative_ids,omitempty"`
	SupportsAssignmentLandingPage     *bool                     `json:"supports_assignment_landing_page,omitempty"`
	SupportsAssignmentMerge           *bool                     `json:"supports_assignment_merge,omitempty"`
	SupportsAssignmentTrackers        *bool                     `json:"supports_assignment_trackers,omitempty"`
	SupportsProvenance                *bool                     `json:"supports_provenance,omitempty"`
	SupportsRegistryPolicyEnforcement *bool                     `json:"supports_registry_policy_enforcement,omitempty"`
}

// CreativeMultiplicityCaps declares pre-call build_creative fan-out
// discriminators so a buyer can tell, before sending max_creatives /
// max_variants, whether this agent supports catalog/signal fan-out or variants
// and what per-call limits apply.
type CreativeMultiplicityCaps struct {
	SupportsCatalogFanout    *bool    `json:"supports_catalog_fanout,omitempty"`
	MaxCreativesLimit        *int     `json:"max_creatives_limit,omitempty"`
	SupportsSignalFanout     *bool    `json:"supports_signal_fanout,omitempty"`
	MaxSignalConditionsLimit *int     `json:"max_signal_conditions_limit,omitempty"`
	SupportsVariants         *bool    `json:"supports_variants,omitempty"`
	MaxVariantsLimit         *int     `json:"max_variants_limit,omitempty"`
	VariantDimensions        []string `json:"variant_dimensions,omitempty"`
	SelectionStrategies      []string `json:"selection_strategies,omitempty"`
}

type CreativeSupportedFormat struct {
	CapabilityID string                   `json:"capability_id,omitempty"`
	Format       ProductFormatDeclaration `json:"format"`
}

// RequestSigningCapabilities declares RFC 9421 signing policy.
type RequestSigningCapabilities struct {
	Supported                   bool     `json:"supported"`
	CoversContentDigest         string   `json:"covers_content_digest,omitempty"`
	RequiredFor                 []string `json:"required_for,omitempty"`
	WarnFor                     []string `json:"warn_for,omitempty"`
	SupportedFor                []string `json:"supported_for,omitempty"`
	ProtocolMethodsSupportedFor []string `json:"protocol_methods_supported_for,omitempty"`
	ProtocolMethodsWarnFor      []string `json:"protocol_methods_warn_for,omitempty"`
	ProtocolMethodsRequiredFor  []string `json:"protocol_methods_required_for,omitempty"`
	OperationSources            []string `json:"operation_sources,omitempty"`
	Profiles                    []string `json:"profiles,omitempty"`
}

// WebhookSigningCapabilities declares RFC 9421 webhook-signature policy —
// what this agent emits on outbound webhook deliveries. Top-level peer of
// RequestSigning. Profile is a closed enum ("adcp/webhook-signing/v1"); the
// value MUST match the tag= on the on-wire Signature-Input header.
type WebhookSigningCapabilities struct {
	Supported                   bool                    `json:"supported"`
	Profile                     string                  `json:"profile,omitempty"`
	Algorithms                  []string                `json:"algorithms,omitempty"`
	LegacyHMACFallback          *bool                   `json:"legacy_hmac_fallback,omitempty"`
	DeliveryRetryHorizonSeconds *int                    `json:"delivery_retry_horizon_seconds,omitempty"`
	Profiles                    []WebhookSigningProfile `json:"profiles,omitempty"`
}

// IdentityCapabilities declares operator identity posture — key-scoping and
// compromise-response controls. All fields advisory in 3.x; receivers use
// them to reason about blast radius and revocation latency at onboarding.
type IdentityCapabilities struct {
	BrandJSONURL             string                          `json:"brand_json_url,omitempty"`
	PerPrincipalKeyIsolation *bool                           `json:"per_principal_key_isolation,omitempty"`
	KeyOrigins               *IdentityKeyOrigins             `json:"key_origins,omitempty"`
	CompromiseNotification   *IdentityCompromiseNotification `json:"compromise_notification,omitempty"`
}

type WholesaleFeedVersioningCaps struct {
	Supported              bool  `json:"supported"`
	PricingVersionSeparate *bool `json:"pricing_version_separate,omitempty"`
	CacheScopeAccount      *bool `json:"cache_scope_account,omitempty"`
}

type WholesaleFeedWebhooksCaps struct {
	Supported  bool     `json:"supported"`
	EventTypes []string `json:"event_types,omitempty"`
}

// IdentityKeyOrigins maps signing-key purpose → publishing origin so
// counterparties can verify origin separation at onboarding.
type IdentityKeyOrigins struct {
	GovernanceSigning string `json:"governance_signing,omitempty"`
	RequestSigning    string `json:"request_signing,omitempty"`
	WebhookSigning    string `json:"webhook_signing,omitempty"`
	TMPSigning        string `json:"tmp_signing,omitempty"`
}

// IdentityCompromiseNotification declares whether this agent emits and/or
// subscribes to the identity.compromise_notification webhook event on key
// revocation due to known or suspected compromise.
type IdentityCompromiseNotification struct {
	Emits   *bool `json:"emits,omitempty"`
	Accepts *bool `json:"accepts,omitempty"`
}

// ComplianceTestingCapabilities declares supported comply_test_controller
// scenarios. scenarios is required when the block is present.
type ComplianceTestingCapabilities struct {
	Scenarios []string `json:"scenarios"`
}

// BrandReference identifies a brand by domain, optionally scoped to a specific
// brand within a house portfolio. Industries and DataSubjectContestation are
// inline overrides for callers that cannot modify the brand's canonical
// brand.json — used by governance to resolve Annex III vertical detection and
// GDPR Art 22(3) contestation contacts when brand.json is out of reach.
//
// Countries is a set of ISO 3166-1 alpha-2 codes that qualifies the advertiser
// (AdCP 3.2: part of the advertiser identity key, which producers sort
// lexicographically; AdCP 3.3: an account attribute that filters a lookup). The
// wire shape is the same in both. BrandKitOverride is the per-call override of
// the logo, colors, voice and tagline that brand.json would otherwise supply.
type BrandReference struct {
	Domain                  string                   `json:"domain"`
	BrandID                 string                   `json:"brand_id,omitempty"`
	Countries               []string                 `json:"countries,omitempty"`
	Industries              []string                 `json:"industries,omitempty"`
	DataSubjectContestation *DataSubjectContestation `json:"data_subject_contestation,omitempty"`
	BrandKitOverride        *BrandKitOverride        `json:"brand_kit_override,omitempty"`
}

// BrandKitOverride is the inline brand-kit override of a BrandReference
// (core/brand-ref.json brand_kit_override). The schema leaves the object open
// (additionalProperties: true); like the other open inline objects it is a
// plain struct that ignores unknown keys on decode.
type BrandKitOverride struct {
	Logo    *ImageAsset             `json:"logo,omitempty"`
	Colors  *BrandKitOverrideColors `json:"colors,omitempty"`
	Voice   string                  `json:"voice,omitempty"`
	Tagline string                  `json:"tagline,omitempty"`
}

// BrandKitOverrideColors holds the per-slot color overrides (hex strings) of a
// BrandKitOverride. The merge with brand.json is per slot, so an absent slot
// stays absent.
type BrandKitOverrideColors struct {
	Primary   string `json:"primary,omitempty"`
	Secondary string `json:"secondary,omitempty"`
	Accent    string `json:"accent,omitempty"`
}

// AccountReference identifies an advertiser account (core/account-ref.json): by
// the seller-assigned AccountID, or by Brand + Operator. OperatorUnit (only its
// id counts), Currency, Timezone and Sandbox qualify the second form: part of
// the natural account key in AdCP 3.2, lookup filters on the account in 3.3,
// with the same wire shape in both.
type AccountReference struct {
	AccountID    string          `json:"account_id,omitempty"`
	Brand        *BrandReference `json:"brand,omitempty"`
	Operator     string          `json:"operator,omitempty"`
	OperatorUnit *OperatorUnit   `json:"operator_unit,omitempty"`
	Currency     string          `json:"currency,omitempty"`
	Timezone     string          `json:"timezone,omitempty"`
	Sandbox      bool            `json:"sandbox,omitempty"`
}

// PublisherPropertySelector is the flattened union of the three variants in
// publisher-property-selector.json. SelectionType is the discriminator:
//
//	"all":     set PublisherDomain only.
//	"by_id":   set PublisherDomain + PropertyIDs.
//	"by_tag":  set PublisherDomain + PropertyTags.
type PublisherPropertySelector struct {
	PublisherDomain string   `json:"publisher_domain"`
	SelectionType   string   `json:"selection_type"`
	PropertyIDs     []string `json:"property_ids,omitempty"`
	PropertyTags    []string `json:"property_tags,omitempty"`
}

type AccountResult struct {
	AccountID    string                   `json:"account_id"`
	Brand        *BrandReference          `json:"brand,omitempty"`
	Operator     string                   `json:"operator,omitempty"`
	Action       string                   `json:"action"`
	Status       string                   `json:"status"`
	AccountScope string                   `json:"account_scope,omitempty"`
	Setup        *AccountSetup            `json:"setup,omitempty"`
	PaymentTerms string                   `json:"payment_terms,omitempty"`
	Billing      string                   `json:"billing,omitempty"`
	RequestID    string                   `json:"request_id,omitempty"`
	Resolution   AccountRequestResolution `json:"resolution,omitempty"`
}

type AccountSetup struct {
	URL       string             `json:"url,omitempty"`
	Message   string             `json:"message"`
	ExpiresAt string             `json:"expires_at,omitempty"`
	Kind      PendingActionKind  `json:"kind,omitempty"`
	WaitingOn PendingActionParty `json:"waiting_on,omitempty"`
}

// GovernanceResult is one account of a sync_governance response. A "synced"
// result carries GovernanceAgents and no Errors; a "failed" one carries Errors
// and no GovernanceAgents.
type GovernanceResult struct {
	Account          *GovernanceAccount `json:"account"`
	Status           string             `json:"status"`
	GovernanceAgents []GovernanceAgent  `json:"governance_agents,omitempty"`
	Errors           []AdcpError        `json:"errors,omitempty"`
}

// MarshalJSON encodes the result with each governance agent reduced to its
// url. The response item of sync_governance carries no other property
// (additionalProperties: false), and GovernanceAgent.Authentication is the
// credential the buyer sent, so a result built from the request's agents must
// not echo it back.
func (r GovernanceResult) MarshalJSON() ([]byte, error) {
	type governanceResult GovernanceResult
	if r.GovernanceAgents != nil {
		agents := make([]GovernanceAgent, len(r.GovernanceAgents))
		for i, a := range r.GovernanceAgents {
			agents[i] = GovernanceAgent{URL: a.URL}
		}
		r.GovernanceAgents = agents
	}

	return json.Marshal(governanceResult(r))
}

// GovernanceAccount is the account reference of a sync_governance request and
// response (core/account-ref.json): by the seller-assigned AccountID, or by
// Brand + Operator, which OperatorUnit (only its id counts), Currency, Timezone
// and Sandbox qualify. It is the same wire shape as AccountReference.
type GovernanceAccount struct {
	AccountID    string          `json:"account_id,omitempty"`
	Brand        *BrandReference `json:"brand,omitempty"`
	Operator     string          `json:"operator,omitempty"`
	OperatorUnit *OperatorUnit   `json:"operator_unit,omitempty"`
	Currency     string          `json:"currency,omitempty"`
	Timezone     string          `json:"timezone,omitempty"`
	// Sandbox is a pointer so an explicit false survives encoding; nil means
	// the production account, as does false.
	Sandbox *bool `json:"sandbox,omitempty"`
}

// GovernanceAgent is a governance agent of an account. One Go type serves two
// wire items: the sync_governance request item (url and a required
// authentication) and the response item (url only, closed). Authentication is
// therefore encoded only when set; a request must set it, a response must not
// (GovernanceResult drops it).
type GovernanceAgent struct {
	URL string `json:"url"`
	// Authentication is what the seller presents when it calls the agent. The
	// tag has no omitempty because MarshalJSON owns the omission of a nil
	// value.
	Authentication *GovernanceAgentAuthentication `json:"authentication"`

	// Categories is not a property of either wire item, so it is never sent.
	// It is still read from an older payload that carries categories. It has
	// no equivalent in the schema.
	//
	// Deprecated: the schema has no such key; it is not sent (still read from
	// older payloads). Will be removed in the next major version.
	Categories []string `json:"-"`
}

// MarshalJSON encodes url, and authentication when it is set.
func (a GovernanceAgent) MarshalJSON() ([]byte, error) {
	out := struct {
		URL            string                         `json:"url"`
		Authentication *GovernanceAgentAuthentication `json:"authentication,omitempty"`
	}{URL: a.URL, Authentication: a.Authentication}

	return json.Marshal(out)
}

// UnmarshalJSON decodes the agent and fills the deprecated Categories from a
// legacy categories key when present, as before it left the wire.
func (a *GovernanceAgent) UnmarshalJSON(data []byte) error {
	type governanceAgent GovernanceAgent
	var d governanceAgent
	if err := json.Unmarshal(data, &d); err != nil {
		return err
	}
	var legacy struct {
		Categories []string `json:"categories"`
	}
	if err := json.Unmarshal(data, &legacy); err != nil {
		return err
	}
	d.Categories = legacy.Categories
	*a = GovernanceAgent(d)

	return nil
}

// GovernanceAgentAuthentication is the authentication the seller presents when
// it calls a governance agent (the authentication property of the
// sync_governance request's governance agent). Schemes holds exactly
// "Bearer"; Credentials is the secret (at least 32 characters), so do not
// log it.
type GovernanceAgentAuthentication struct {
	Schemes     []string `json:"schemes"`
	Credentials string   `json:"credentials"`
}

type ProductsData struct {
	Status               string                             `json:"status"`
	Products             []Product                          `json:"products"`
	RefinementApplied    []GetProductsRefinementAppliedItem `json:"refinement_applied,omitempty"`
	WholesaleFeedVersion string                             `json:"wholesale_feed_version,omitempty"`
	PricingVersion       string                             `json:"pricing_version,omitempty"`
	CacheScope           string                             `json:"cache_scope,omitempty"`
	Unchanged            *bool                              `json:"unchanged,omitempty"`
	Sandbox              bool                               `json:"sandbox,omitempty"`
	Context              any                                `json:"context,omitempty"`
	// ForceSendFields is a list of Go field names (e.g. "Sandbox") to
	// unconditionally include in the encoded response. By default, fields with
	// empty values are omitted, so Sandbox false is not sent. Any field in this
	// field's adcp tag that appears in ForceSendFields is sent even when it holds
	// its zero value. It is an error to name a field that is not in the tag. The
	// list is for sending: decoding does not fill it, so a received false is read
	// as not sent. See sendfields.go.
	ForceSendFields []string `json:"-" adcp:"Sandbox"`
}

// emptyProductsWire decides how a get_products response with no products
// encodes the products member, as media-buy/get-products-response.json asks.
// The schema's if/then/else requires products[] on a standard response, and
// forbids it when unchanged is present (a wholesale "unchanged" confirmation)
// or when status is rejected (get-products-rejected.json). On status failed it
// does not require products; the SDK omits an empty list there too, as
// AdCP 3.3 rc.3 also does. It returns the raw `[]` when the member must be
// present and nil when it must be absent. This holds under 3.2.2 and 3.3 rc.3.
func emptyProductsWire(status string, unchanged *bool) json.RawMessage {
	if unchanged != nil || status == TaskStatusRejected || status == TaskStatusFailed {
		return nil
	}

	return json.RawMessage(`[]`)
}

// MarshalJSON keeps an empty products list on a standard response. Products is
// omitempty in the generated struct, so an empty or nil list would otherwise
// drop the member the schema requires. A non-empty list encodes as it always
// did, whatever the status.
func (r GetProductsResponse) MarshalJSON() ([]byte, error) {
	type getProductsResponse GetProductsResponse
	if len(r.Products) > 0 {
		return json.Marshal(getProductsResponse(r))
	}

	return json.Marshal(struct {
		getProductsResponse
		Products json.RawMessage `json:"products,omitempty"`
	}{getProductsResponse(r), emptyProductsWire(r.Status, r.Unchanged)})
}

// MarshalJSON writes an empty or nil Products as `[]` on a standard response,
// not `null`, and omits it where the schema forbids it; see emptyProductsWire.
func (d ProductsData) MarshalJSON() ([]byte, error) {
	type productsData ProductsData
	var base []byte
	var err error
	if len(d.Products) > 0 {
		base, err = json.Marshal(productsData(d))
	} else {
		base, err = json.Marshal(struct {
			productsData
			Products json.RawMessage `json:"products,omitempty"`
		}{productsData(d), emptyProductsWire(d.Status, d.Unchanged)})
	}
	if err != nil {
		return nil, err
	}

	return applySendFields[ProductsData](base, productsData(d))
}

// PricingOption is the flattened union of all variants in pricing-option.json.
// The schema is a oneOf of 9 pricing models (cpm, vcpm, cpc, cpcv, cpv, cpp,
// cpa, flat_rate, time); the Go representation carries every variant's fields
// so a single struct type can be constructed for any model. PricingModel is
// the discriminator; callers MUST only set fields that apply to their model.
//
// Fields by variant:
//
//	cpm / vcpm / cpc / cpcv / cpv / cpp:
//	  FixedPrice present for fixed-price models OR FloorPrice + PriceGuidance
//	  for auction models; MaxBid for auction models to interpret bid_price as
//	  a ceiling.
//	cpa:
//	  FixedPrice present, EventSourceID, EventType; CustomEventName when
//	  EventType="custom"; EligibleAdjustments for adjustment filtering.
//	flat_rate:
//	  FixedPrice present.
//	time:
//	  FixedPrice present, Parameters for duration/unit specifics.
//	All variants: PricingOptionID, Currency, MinSpendPerPackage, PriceBreakdown.
//
// FixedPrice is a pointer because the schema oneOf requires field presence for
// fixed-price variants. Go represents that presence with non-nil; use Float64(0)
// if an explicit zero fixed price is intentional.
type PricingOption struct {
	PricingOptionID            string   `json:"pricing_option_id"`
	PricingModel               string   `json:"pricing_model"`
	Currency                   string   `json:"currency"`
	FixedPrice                 *float64 `json:"fixed_price,omitempty"`
	FloorPrice                 float64  `json:"floor_price,omitempty"`
	MinSpendPerPackage         float64  `json:"min_spend_per_package,omitempty"`
	MaxBid                     *bool    `json:"max_bid,omitempty"`
	PriceGuidance              any      `json:"price_guidance,omitempty"`
	PriceBreakdown             any      `json:"price_breakdown,omitempty"`
	EventSourceID              string   `json:"event_source_id,omitempty"`
	EventType                  string   `json:"event_type,omitempty"`
	CustomEventName            string   `json:"custom_event_name,omitempty"`
	EligibleAdjustments        []string `json:"eligible_adjustments,omitempty"`
	Parameters                 any      `json:"parameters,omitempty"`
	CommissionRate             float64  `json:"commission_rate,omitempty"`
	CommissionBasisDescription string   `json:"commission_basis_description,omitempty"`
}

// OptimizationGoal is a flattened representation of the optimization-goal
// oneOf. Extra preserves schema-allowed future fields so read-modify-write
// callers do not strip unknown goal metadata on replacement updates. Extra keys
// that collide with typed fields are ignored when marshaling; set the typed
// field instead.
type OptimizationGoal struct {
	Kind                string                           `json:"kind,omitempty"`
	Metric              string                           `json:"metric,omitempty"`
	ReachUnit           string                           `json:"reach_unit,omitempty"`
	TargetFrequency     *OptimizationGoalTargetFrequency `json:"target_frequency,omitempty"`
	ViewDurationSeconds float64                          `json:"view_duration_seconds,omitempty"`
	Target              OptimizationGoalTarget           `json:"target,omitempty"`
	Priority            int                              `json:"priority,omitempty"`
	EventSources        []OptimizationGoalEventSource    `json:"event_sources,omitempty"`
	AttributionWindow   *AttributionWindow               `json:"attribution_window,omitempty"`
	Extra               map[string]any                   `json:"-"`
}

func (g OptimizationGoal) MarshalJSON() ([]byte, error) {
	out := make(map[string]any, len(g.Extra))
	for k, v := range g.Extra {
		if isOptimizationGoalTypedJSONField(k) {
			continue
		}
		out[k] = v
	}
	if g.Kind != "" {
		out["kind"] = g.Kind
	}
	if g.Metric != "" {
		out["metric"] = g.Metric
	}
	if g.ReachUnit != "" {
		out["reach_unit"] = g.ReachUnit
	}
	if g.TargetFrequency != nil {
		out["target_frequency"] = g.TargetFrequency
	}
	if g.ViewDurationSeconds != 0 {
		out["view_duration_seconds"] = g.ViewDurationSeconds
	}
	if !isNilOptimizationGoalTarget(g.Target) {
		out["target"] = g.Target
	}
	if g.Priority != 0 {
		out["priority"] = g.Priority
	}
	if len(g.EventSources) > 0 {
		out["event_sources"] = g.EventSources
	}
	if g.AttributionWindow != nil {
		out["attribution_window"] = g.AttributionWindow
	}
	return json.Marshal(out)
}

func isOptimizationGoalTypedJSONField(key string) bool {
	switch key {
	case "kind",
		"metric",
		"reach_unit",
		"target_frequency",
		"view_duration_seconds",
		"target",
		"priority",
		"event_sources",
		"attribution_window":
		return true
	default:
		return false
	}
}

func (g *OptimizationGoal) UnmarshalJSON(data []byte) error {
	var typed struct {
		Kind                string                           `json:"kind,omitempty"`
		Metric              string                           `json:"metric,omitempty"`
		ReachUnit           string                           `json:"reach_unit,omitempty"`
		TargetFrequency     *OptimizationGoalTargetFrequency `json:"target_frequency,omitempty"`
		ViewDurationSeconds float64                          `json:"view_duration_seconds,omitempty"`
		Target              json.RawMessage                  `json:"target,omitempty"`
		Priority            int                              `json:"priority,omitempty"`
		EventSources        []OptimizationGoalEventSource    `json:"event_sources,omitempty"`
		AttributionWindow   *AttributionWindow               `json:"attribution_window,omitempty"`
	}
	if err := json.Unmarshal(data, &typed); err != nil {
		return err
	}

	var raw map[string]json.RawMessage
	if err := json.Unmarshal(data, &raw); err != nil {
		return err
	}
	for key := range raw {
		if isOptimizationGoalTypedJSONField(key) {
			delete(raw, key)
		}
	}

	var target OptimizationGoalTarget
	if len(typed.Target) > 0 && string(typed.Target) != "null" {
		var err error
		target, err = unmarshalOptimizationGoalTarget(typed.Target)
		if err != nil {
			return err
		}
	}

	*g = OptimizationGoal{
		Kind:                typed.Kind,
		Metric:              typed.Metric,
		ReachUnit:           typed.ReachUnit,
		TargetFrequency:     typed.TargetFrequency,
		ViewDurationSeconds: typed.ViewDurationSeconds,
		Target:              target,
		Priority:            typed.Priority,
		EventSources:        typed.EventSources,
		AttributionWindow:   typed.AttributionWindow,
	}
	if len(raw) == 0 {
		g.Extra = nil
		return nil
	}
	g.Extra = make(map[string]any, len(raw))
	for k, v := range raw {
		var value any
		if err := json.Unmarshal(v, &value); err != nil {
			return err
		}
		g.Extra[k] = value
	}
	return nil
}

// OptimizationGoalTarget is a typed optimization-goal target variant.
// Unknown future target objects decode as *OptimizationGoalRawTarget.
// Go types do not enforce which target kinds are legal for metric vs event
// goals; sellers should still validate the full OptimizationGoal against the
// schema and their product capabilities.
type OptimizationGoalTarget interface {
	isOptimizationGoalTarget()
}

// OptimizationGoalCostPerTarget is a target cost per unit of the metric or
// conversion event. MarshalJSON emits kind=cost_per.
type OptimizationGoalCostPerTarget struct {
	Kind  string         `json:"kind"`
	Value float64        `json:"value"`
	Extra map[string]any `json:"-"`
}

func (OptimizationGoalCostPerTarget) isOptimizationGoalTarget() {}

func (t OptimizationGoalCostPerTarget) MarshalJSON() ([]byte, error) {
	return marshalOptimizationGoalTarget("cost_per", t.Value, true, t.Extra)
}

func (t *OptimizationGoalCostPerTarget) UnmarshalJSON(data []byte) error {
	var typed struct {
		Kind  string  `json:"kind"`
		Value float64 `json:"value"`
	}
	if err := json.Unmarshal(data, &typed); err != nil {
		return err
	}
	t.Kind = typed.Kind
	t.Value = typed.Value
	extra, err := unmarshalOptimizationGoalTargetExtra(data, "kind", "value")
	if err != nil {
		return err
	}
	t.Extra = extra
	return nil
}

// OptimizationGoalThresholdRateTarget is a minimum per-impression target rate.
// MarshalJSON emits kind=threshold_rate.
type OptimizationGoalThresholdRateTarget struct {
	Kind  string         `json:"kind"`
	Value float64        `json:"value"`
	Extra map[string]any `json:"-"`
}

func (OptimizationGoalThresholdRateTarget) isOptimizationGoalTarget() {}

func (t OptimizationGoalThresholdRateTarget) MarshalJSON() ([]byte, error) {
	return marshalOptimizationGoalTarget("threshold_rate", t.Value, true, t.Extra)
}

func (t *OptimizationGoalThresholdRateTarget) UnmarshalJSON(data []byte) error {
	var typed struct {
		Kind  string  `json:"kind"`
		Value float64 `json:"value"`
	}
	if err := json.Unmarshal(data, &typed); err != nil {
		return err
	}
	t.Kind = typed.Kind
	t.Value = typed.Value
	extra, err := unmarshalOptimizationGoalTargetExtra(data, "kind", "value")
	if err != nil {
		return err
	}
	t.Extra = extra
	return nil
}

// OptimizationGoalPerAdSpendTarget is a return per unit of ad spend target.
// MarshalJSON emits kind=per_ad_spend.
type OptimizationGoalPerAdSpendTarget struct {
	Kind  string         `json:"kind"`
	Value float64        `json:"value"`
	Extra map[string]any `json:"-"`
}

func (OptimizationGoalPerAdSpendTarget) isOptimizationGoalTarget() {}

func (t OptimizationGoalPerAdSpendTarget) MarshalJSON() ([]byte, error) {
	return marshalOptimizationGoalTarget("per_ad_spend", t.Value, true, t.Extra)
}

func (t *OptimizationGoalPerAdSpendTarget) UnmarshalJSON(data []byte) error {
	var typed struct {
		Kind  string  `json:"kind"`
		Value float64 `json:"value"`
	}
	if err := json.Unmarshal(data, &typed); err != nil {
		return err
	}
	t.Kind = typed.Kind
	t.Value = typed.Value
	extra, err := unmarshalOptimizationGoalTargetExtra(data, "kind", "value")
	if err != nil {
		return err
	}
	t.Extra = extra
	return nil
}

// OptimizationGoalMaximizeValueTarget maximizes total conversion value within
// budget. MarshalJSON emits kind=maximize_value.
type OptimizationGoalMaximizeValueTarget struct {
	Kind  string         `json:"kind"`
	Extra map[string]any `json:"-"`
}

func (OptimizationGoalMaximizeValueTarget) isOptimizationGoalTarget() {}

func (t OptimizationGoalMaximizeValueTarget) MarshalJSON() ([]byte, error) {
	return marshalOptimizationGoalTarget("maximize_value", 0, false, t.Extra)
}

func (t *OptimizationGoalMaximizeValueTarget) UnmarshalJSON(data []byte) error {
	var typed struct {
		Kind string `json:"kind"`
	}
	if err := json.Unmarshal(data, &typed); err != nil {
		return err
	}
	t.Kind = typed.Kind
	extra, err := unmarshalOptimizationGoalTargetExtra(data, "kind")
	if err != nil {
		return err
	}
	t.Extra = extra
	return nil
}

// OptimizationGoalRawTarget preserves unknown future target variants.
type OptimizationGoalRawTarget struct {
	Kind  string         `json:"kind,omitempty"`
	Extra map[string]any `json:"-"`
}

func (OptimizationGoalRawTarget) isOptimizationGoalTarget() {}

func (t OptimizationGoalRawTarget) MarshalJSON() ([]byte, error) {
	out := make(map[string]any, len(t.Extra))
	for k, v := range t.Extra {
		if k == "kind" {
			continue
		}
		out[k] = v
	}
	if t.Kind != "" {
		out["kind"] = t.Kind
	}
	return json.Marshal(out)
}

func (t *OptimizationGoalRawTarget) UnmarshalJSON(data []byte) error {
	var typed struct {
		Kind string `json:"kind"`
	}
	if err := json.Unmarshal(data, &typed); err != nil {
		return err
	}
	t.Kind = typed.Kind
	extra, err := unmarshalOptimizationGoalTargetExtra(data, "kind")
	if err != nil {
		return err
	}
	t.Extra = extra
	return nil
}

func unmarshalOptimizationGoalTarget(data []byte) (OptimizationGoalTarget, error) {
	var typed struct {
		Kind string `json:"kind"`
	}
	if err := json.Unmarshal(data, &typed); err != nil {
		return nil, err
	}
	switch typed.Kind {
	case "cost_per":
		var target OptimizationGoalCostPerTarget
		if err := json.Unmarshal(data, &target); err != nil {
			return nil, err
		}
		return &target, nil
	case "threshold_rate":
		var target OptimizationGoalThresholdRateTarget
		if err := json.Unmarshal(data, &target); err != nil {
			return nil, err
		}
		return &target, nil
	case "per_ad_spend":
		var target OptimizationGoalPerAdSpendTarget
		if err := json.Unmarshal(data, &target); err != nil {
			return nil, err
		}
		return &target, nil
	case "maximize_value":
		var target OptimizationGoalMaximizeValueTarget
		if err := json.Unmarshal(data, &target); err != nil {
			return nil, err
		}
		return &target, nil
	default:
		var target OptimizationGoalRawTarget
		if err := json.Unmarshal(data, &target); err != nil {
			return nil, err
		}
		return &target, nil
	}
}

func marshalOptimizationGoalTarget(kind string, value float64, includeValue bool, extra map[string]any) ([]byte, error) {
	out := make(map[string]any, len(extra))
	for k, v := range extra {
		if k == "kind" || k == "value" {
			continue
		}
		out[k] = v
	}
	out["kind"] = kind
	if includeValue {
		out["value"] = value
	}
	return json.Marshal(out)
}

func isNilOptimizationGoalTarget(target OptimizationGoalTarget) bool {
	switch t := target.(type) {
	case nil:
		return true
	case *OptimizationGoalCostPerTarget:
		return t == nil
	case *OptimizationGoalThresholdRateTarget:
		return t == nil
	case *OptimizationGoalPerAdSpendTarget:
		return t == nil
	case *OptimizationGoalMaximizeValueTarget:
		return t == nil
	case *OptimizationGoalRawTarget:
		return t == nil
	default:
		return false
	}
}

func unmarshalOptimizationGoalTargetExtra(data []byte, typedKeys ...string) (map[string]any, error) {
	var raw map[string]json.RawMessage
	if err := json.Unmarshal(data, &raw); err != nil {
		return nil, err
	}
	for _, key := range typedKeys {
		delete(raw, key)
	}
	if len(raw) == 0 {
		return nil, nil
	}
	extra := make(map[string]any, len(raw))
	for k, v := range raw {
		var value any
		if err := json.Unmarshal(v, &value); err != nil {
			return nil, err
		}
		extra[k] = value
	}
	return extra, nil
}

type MediaBuyListItem struct {
	MediaBuyID string    `json:"media_buy_id"`
	Status     string    `json:"status"`
	Currency   string    `json:"currency"`
	Packages   []Package `json:"packages"`
}

// MediaBuyData is one item in a get_media_buys response.
type MediaBuyData struct {
	MediaBuyID       string                    `json:"media_buy_id"`
	Account          *Account                  `json:"account,omitempty"`
	Status           string                    `json:"status"`
	Health           string                    `json:"health,omitempty"`
	Impairments      []Impairment              `json:"impairments,omitempty"`
	AvailableActions []MediaBuyAvailableAction `json:"available_actions,omitempty"`
	Currency         string                    `json:"currency"`
	TotalBudget      float64                   `json:"total_budget"`
	StartTime        string                    `json:"start_time,omitempty"`
	EndTime          string                    `json:"end_time,omitempty"`
	InvoiceRecipient *BusinessEntity           `json:"invoice_recipient,omitempty"`
	// ConfirmedAt is when the seller committed the buy. Empty means not yet
	// confirmed (deferred or manual approval) and encodes as null: the schema
	// requires the key and allows null. MarshalJSON writes it.
	ConfirmedAt             string                 `json:"confirmed_at"`
	Cancellation            any                    `json:"cancellation,omitempty"`
	CreativeDeadline        string                 `json:"creative_deadline,omitempty"`
	Revision                int                    `json:"revision,omitempty"`
	CreatedAt               string                 `json:"created_at,omitempty"`
	UpdatedAt               string                 `json:"updated_at,omitempty"`
	ValidActions            []string               `json:"valid_actions,omitempty"`
	History                 []MediaBuyHistoryEntry `json:"history,omitempty"`
	Packages                []PackageStatus        `json:"packages"`
	Context                 any                    `json:"context,omitempty"`
	Ext                     any                    `json:"ext,omitempty"`
	CancellationEffectiveAt string                 `json:"cancellation_effective_at,omitempty"`
	CompletedAt             string                 `json:"completed_at,omitempty"`
	ExpectedConfirmationAt  string                 `json:"expected_confirmation_at,omitempty"`
	LineageReason           MediaBuyLineageReason  `json:"lineage_reason,omitempty"`
	PredecessorMediaBuyID   string                 `json:"predecessor_media_buy_id,omitempty"`
}

// ImpairmentTransition records the resource status change that opened an
// impairment.
type ImpairmentTransition struct {
	From string `json:"from,omitempty"`
	To   string `json:"to"`
}

// Impairment is an open upstream dependency state that affects a media buy.
type Impairment struct {
	ImpairmentID string               `json:"impairment_id"`
	ResourceType string               `json:"resource_type"`
	ResourceID   string               `json:"resource_id"`
	PackageIDs   []string             `json:"package_ids"`
	Transition   ImpairmentTransition `json:"transition"`
	ReasonCode   string               `json:"reason_code"`
	Reason       string               `json:"reason,omitempty"`
	ObservedAt   string               `json:"observed_at"`
	Remediation  string               `json:"remediation,omitempty"`
}

// MarshalJSON keeps the two wire rules the struct tags cannot express:
//   - confirmed_at is required and nullable: an empty ConfirmedAt encodes as
//     null, not as an absent key.
//   - an explicitly empty valid_actions array stays: [] means no actions are
//     available, omission means the seller did not say.
//
// The outer fields shadow the embedded ones of the same name, so the encoder
// does the work in one pass.
func (d MediaBuyData) MarshalJSON() ([]byte, error) {
	type mediaBuyData MediaBuyData
	out := struct {
		mediaBuyData
		ConfirmedAt  *string   `json:"confirmed_at"`
		ValidActions *[]string `json:"valid_actions,omitempty"`
	}{mediaBuyData: mediaBuyData(d)}
	if d.ConfirmedAt != "" {
		out.ConfirmedAt = &d.ConfirmedAt
	}
	if d.ValidActions != nil {
		out.ValidActions = &d.ValidActions
	}

	return json.Marshal(out)
}

// MediaBuyHistoryEntry is a get_media_buys revision history entry.
type MediaBuyHistoryEntry struct {
	Revision  int    `json:"revision"`
	Timestamp string `json:"timestamp"`
	Actor     string `json:"actor,omitempty"`
	Action    string `json:"action"`
	Summary   string `json:"summary,omitempty"`
	PackageID string `json:"package_id,omitempty"`
	Ext       any    `json:"ext,omitempty"`
}

// PackageStatus is a package row in get_media_buys. It embeds Package for
// ergonomic construction from create/update state, but marshals only the fields
// modeled by the get_media_buys response schema.
type PackageStatus struct {
	Package
	Currency                  string                    `json:"currency,omitempty"`
	CreativeApprovals         []PackageCreativeApproval `json:"creative_approvals,omitempty"`
	FormatIDsPending          []FormatRef               `json:"format_ids_pending,omitempty"`
	SnapshotUnavailableReason string                    `json:"snapshot_unavailable_reason,omitempty"`
	Snapshot                  *PackageSnapshot          `json:"snapshot,omitempty"`
}

func (p PackageStatus) MarshalJSON() ([]byte, error) {
	out := map[string]any{"package_id": p.PackageID}
	if p.ProductID != "" {
		out["product_id"] = p.ProductID
	}
	if p.Budget != 0 {
		out["budget"] = p.Budget
	}
	if p.BidPrice != 0 {
		out["bid_price"] = p.BidPrice
	}
	if p.Impressions != 0 {
		out["impressions"] = p.Impressions
	}
	if p.Currency != "" {
		out["currency"] = p.Currency
	}
	if p.StartTime != "" {
		out["start_time"] = p.StartTime
	}
	if p.EndTime != "" {
		out["end_time"] = p.EndTime
	}
	if p.Paused != nil {
		out["paused"] = p.Paused
	}
	if p.Canceled != nil {
		out["canceled"] = p.Canceled
	}
	if p.Cancellation != nil {
		out["cancellation"] = p.Cancellation
	}
	if p.CreativeDeadline != "" {
		out["creative_deadline"] = p.CreativeDeadline
	}
	if p.TargetingOverlay != nil {
		out["targeting_overlay"] = p.TargetingOverlay
	}
	if p.Context != nil {
		out["context"] = p.Context
	}
	if p.Ext != nil {
		out["ext"] = p.Ext
	}
	if len(p.CreativeApprovals) > 0 {
		out["creative_approvals"] = p.CreativeApprovals
	}
	if len(p.FormatIDsPending) > 0 {
		out["format_ids_pending"] = p.FormatIDsPending
	}
	if p.SnapshotUnavailableReason != "" {
		out["snapshot_unavailable_reason"] = p.SnapshotUnavailableReason
	}
	if p.Snapshot != nil {
		out["snapshot"] = p.Snapshot
	}
	return json.Marshal(out)
}

type PackageCreativeApproval struct {
	CreativeID         string `json:"creative_id"`
	ApprovalStatus     string `json:"approval_status"`
	RejectionReason    string `json:"rejection_reason,omitempty"`
	ApprovalStatusAsOf string `json:"approval_status_as_of,omitempty"`
	LandingPageURL     string `json:"landing_page_url,omitempty"`
	// InstallmentRefs and Trackers are pointers to slices so that the struct stays
	// comparable, as it was before they were added; nil omits the field.
	InstallmentRefs *[]CanonicalInstallmentRef `json:"installment_refs,omitempty"`
	Trackers        *[]AssignmentTracker       `json:"trackers,omitempty"`
}

type PackageSnapshot struct {
	AsOf             string  `json:"as_of"`
	StalenessSeconds int     `json:"staleness_seconds"`
	Impressions      float64 `json:"impressions"`
	Spend            float64 `json:"spend"`
	Currency         string  `json:"currency,omitempty"`
	Clicks           float64 `json:"clicks,omitempty"`
	PacingIndex      float64 `json:"pacing_index,omitempty"`
	DeliveryStatus   string  `json:"delivery_status,omitempty"`
	Ext              any     `json:"ext,omitempty"`
}

type DeliveryData struct {
	Status             TaskStatus         `json:"status,omitempty"`
	ReportingPeriod    ReportingPeriod    `json:"reporting_period"`
	Currency           string             `json:"currency"`
	MediaBuyDeliveries []MediaBuyDelivery `json:"media_buy_deliveries"`
	Context            any                `json:"context,omitempty"`
}

type ReportingPeriod struct {
	Start    string `json:"start"`
	End      string `json:"end"`
	Timezone string `json:"timezone,omitempty"`
}

// MarshalJSON preserves the schema-required spend field even when it is zero.
func (d DeliveryTotals) MarshalJSON() ([]byte, error) {
	type deliveryTotals DeliveryTotals
	b, err := json.Marshal(deliveryTotals(d))
	if err != nil {
		return nil, err
	}
	var out map[string]any
	if err := json.Unmarshal(b, &out); err != nil {
		return nil, err
	}
	out["spend"] = d.Spend
	return json.Marshal(out)
}

// Render is a rendering variant inside a CreativeFormat. Wired into generated
// CreativeFormat via schemas/generate.py's INLINE_TYPE_HINTS so the format.json
// renders[] oneOf items become []Render instead of []any.
type Render struct {
	Width  int `json:"width"`
	Height int `json:"height"`
}

type AssetSlot struct {
	ItemType           string   `json:"item_type"`
	AssetID            string   `json:"asset_id"`
	AssetType          string   `json:"asset_type"`
	Required           bool     `json:"required"`
	Description        string   `json:"description,omitempty"`
	AcceptedMediaTypes []string `json:"accepted_media_types,omitempty"`
}

type CreativeResult struct {
	CreativeID      string                `json:"creative_id"`
	Action          string                `json:"action"`
	Status          string                `json:"status,omitempty"`
	RejectionReason string                `json:"rejection_reason,omitempty"`
	Errors          []string              `json:"errors,omitempty"`
	StagedUpdate    *CreativeStagedUpdate `json:"staged_update,omitempty"`
}

type CreativeListItem struct {
	CreativeID string    `json:"creative_id"`
	Name       string    `json:"name"`
	FormatID   FormatRef `json:"format_id"`
	Status     string    `json:"status"`
}

type PreviewResult struct {
	ResponseType string    `json:"response_type"`
	Previews     []Preview `json:"previews"`
	ExpiresAt    string    `json:"expires_at"`
}

type Preview struct {
	PreviewID string          `json:"preview_id"`
	Input     map[string]any  `json:"input"`
	Renders   []PreviewRender `json:"renders"`
}

// PreviewRender is one rendered piece of a creative preview
// (creative/preview-render.json), a oneOf on OutputFormat: "url" requires
// PreviewURL, "html" requires PreviewHTML, "both" requires both. The schema
// leaves the variants open (AdCP 3.3 sets additionalProperties: true on all
// three), so unknown keys are ignored on decode.
//
// PreviewHTML is the schema's preview_html: untrusted HTML that a consumer
// renders only as an iframe srcdoc with an empty sandbox token set.
type PreviewRender struct {
	RenderID     string  `json:"render_id"`
	OutputFormat string  `json:"output_format"`
	PreviewURL   string  `json:"preview_url,omitempty"`
	PreviewHTML  string  `json:"preview_html,omitempty"`
	Role         string  `json:"role"`
	Dimensions   *Render `json:"dimensions,omitempty"`

	// Embedding is optional iframe-embedding metadata. It is advisory and never
	// loosens the consumer's own sandbox and CSP.
	Embedding *PreviewEmbedding `json:"embedding,omitempty"`
	// Renderer is optional audit metadata naming the implementation that
	// produced this render. It never grants authority.
	Renderer *PreviewRendererMetadata `json:"renderer,omitempty"`

	// HTML is the earlier name of PreviewHTML. It is never a wire key: the
	// schema has no "html" property, so an HTML render that carried it was
	// invalid. MarshalJSON emits its value as preview_html when PreviewHTML is
	// empty (PreviewHTML wins when both are set), and UnmarshalJSON fills it
	// from preview_html so code that still reads HTML keeps working.
	//
	// Deprecated: use PreviewHTML. HTML is kept so existing code compiles and
	// will be removed in the next major version.
	HTML string `json:"-"`
}

// MarshalJSON encodes the render with the schema's property names. A render
// that sets only the deprecated HTML field is encoded with preview_html, and
// "html" never appears.
func (r PreviewRender) MarshalJSON() ([]byte, error) {
	type previewRender PreviewRender
	if r.PreviewHTML == "" {
		r.PreviewHTML = r.HTML
	}

	return json.Marshal(previewRender(r))
}

// UnmarshalJSON decodes a render and mirrors preview_html into the deprecated
// HTML field, so a reader of either field sees the markup.
func (r *PreviewRender) UnmarshalJSON(data []byte) error {
	type previewRender PreviewRender
	var d previewRender
	if err := json.Unmarshal(data, &d); err != nil {
		return err
	}
	d.HTML = d.PreviewHTML
	*r = PreviewRender(d)

	return nil
}

// PreviewEmbedding is the optional embedding metadata of a PreviewRender
// (creative/preview-render.json embedding). The object is open: unknown keys
// are ignored on decode. RecommendedSandbox is a pointer because the only
// value the schema allows is the empty string, which a plain string with
// omitempty would drop.
type PreviewEmbedding struct {
	RecommendedSandbox *string `json:"recommended_sandbox,omitempty"`
	RequiresHTTPS      *bool   `json:"requires_https,omitempty"`
	SupportsFullscreen *bool   `json:"supports_fullscreen,omitempty"`
	CSPPolicy          string  `json:"csp_policy,omitempty"`
}

// PreviewRendererMetadata identifies the implementation that produced a
// preview render (core/preview-renderer-metadata.json). It records origin and
// safety behavior for audit and never grants authority. The object is open:
// unknown keys are ignored on decode. RenderingOrigin is "platform_native" or
// "agent_approximation".
type PreviewRendererMetadata struct {
	RendererID         string `json:"renderer_id"`
	Version            string `json:"version"`
	Export             string `json:"export"`
	RenderingOrigin    string `json:"rendering_origin"`
	TrackingSuppressed bool   `json:"tracking_suppressed"`
}

type BuildCreativeResult struct {
	CreativeManifest map[string]any `json:"creative_manifest"`
	Sandbox          bool           `json:"sandbox,omitempty"`
}

type SignalID struct {
	Source             string `json:"source"`
	DataProviderDomain string `json:"data_provider_domain,omitempty"`
	AgentURL           string `json:"agent_url,omitempty"`
	ID                 string `json:"id"`
}

// SignalPricing is an alias for VendorPricingOption. Upstream's
// signal-pricing-option.json is a deprecated $ref to vendor-pricing-option.json;
// the two were always the same shape on the wire. Kept here so existing callers
// that reference SignalPricing continue to compile.
type SignalPricing = VendorPricingOption

// Deployment is the flattened union of deployment.json's oneOf variants.
// Type is the discriminator:
//
//	"platform": set Platform (required), AgentURL, Account, ActivationKey.
//	"agent":    set AgentURL (required), ActivationKey.
//
// All variants: IsLive, DeployedAt, EstimatedActivationDurationMinutes.
// Do not mix variant-specific fields — schema validators accept it because
// additionalProperties=true, but the result is semantically wrong.
type Deployment struct {
	Type                               string                 `json:"type"`
	Platform                           string                 `json:"platform,omitempty"`
	AgentURL                           string                 `json:"agent_url,omitempty"`
	Account                            string                 `json:"account,omitempty"`
	IsLive                             *bool                  `json:"is_live,omitempty"`
	ActivationKey                      *ActivationKey         `json:"activation_key,omitempty"`
	DeployedAt                         string                 `json:"deployed_at,omitempty"`
	EstimatedActivationDurationMinutes int                    `json:"estimated_activation_duration_minutes,omitempty"`
	AudienceSize                       *AudienceSize          `json:"audience_size,omitempty"`
	Delivery                           *AudienceSourceRef     `json:"delivery,omitempty"`
	DeliveryError                      *AdcpError             `json:"delivery_error,omitempty"`
	DeliveryStatus                     SignalDeliveryStatus   `json:"delivery_status,omitempty"`
	EffectiveMatchRate                 *float64               `json:"effective_match_rate,omitempty"`
	MatchRateBasis                     AudienceMatchRateBasis `json:"match_rate_basis,omitempty"`
	MatchStatus                        AudienceStatus         `json:"match_status,omitempty"`
	MatchedCount                       *int                   `json:"matched_count,omitempty"`
}

type ActivationKey struct {
	Type      string `json:"type"`
	SegmentID string `json:"segment_id,omitempty"`
	Key       string `json:"key,omitempty"`
	Value     string `json:"value,omitempty"`
}

type CatalogResult struct {
	CatalogID     string `json:"catalog_id"`
	Action        string `json:"action"`
	ItemCount     int    `json:"item_count"`
	ItemsApproved int    `json:"items_approved"`
}

type EventSourceResult struct {
	EventSourceID string            `json:"event_source_id"`
	Action        string            `json:"action"`
	Setup         *EventSourceSetup `json:"setup,omitempty"`
	Archived      *bool             `json:"archived,omitempty"`
	PlatformID    string            `json:"platform_id,omitempty"`
}

// EventSourceSetup provides integration instructions for an event source.
type EventSourceSetup struct {
	Snippet     string `json:"snippet,omitempty"`
	Description string `json:"description,omitempty"`
}

type LogEventResult struct {
	EventsReceived  int `json:"events_received"`
	EventsProcessed int `json:"events_processed"`
}

// --- Collection domain ---

// CollectionList is a managed collection list with optional dynamic filters.
type CollectionList struct {
	ListID      string `json:"list_id"`
	Name        string `json:"name"`
	Description string `json:"description,omitempty"`
	// Account is the account that owns the list (core/account-ref.json),
	// returned in account_id form.
	Account *AccountReference `json:"account,omitempty"`
	// Principal is not a property of collection-list.json, so it is never
	// sent. It is still read from an older payload that carries principal.
	// The schema's account is a reference to an advertiser account, not a
	// principal identifier, so a value set here is not copied into it.
	//
	// Deprecated: the schema has no such key; it is not sent (still read from
	// older payloads). Will be removed in the next major version. Use Account.
	Principal          string                 `json:"-"`
	BaseCollections    []BaseCollectionSource `json:"base_collections,omitempty"`
	Filters            *CollectionListFilters `json:"filters,omitempty"`
	Brand              *BrandReference        `json:"brand,omitempty"`
	WebhookURL         string                 `json:"webhook_url,omitempty"`
	CacheDurationHours int                    `json:"cache_duration_hours,omitempty"`
	CreatedAt          string                 `json:"created_at,omitempty"`
	UpdatedAt          string                 `json:"updated_at,omitempty"`
	CollectionCount    int                    `json:"collection_count,omitempty"`
}

// UnmarshalJSON decodes the list and fills the deprecated Principal from a
// legacy principal key when present, as before it left the wire.
func (l *CollectionList) UnmarshalJSON(data []byte) error {
	type collectionList CollectionList
	var d collectionList
	if err := json.Unmarshal(data, &d); err != nil {
		return err
	}
	var legacy struct {
		Principal string `json:"principal"`
	}
	if err := json.Unmarshal(data, &legacy); err != nil {
		return err
	}
	d.Principal = legacy.Principal
	*l = CollectionList(d)

	return nil
}

// BaseCollectionSource selects collections for a collection list.
// Use one of the constructor functions: ByDistributionIDs, ByPublisherCollections, ByPublisherGenres.
type BaseCollectionSource struct {
	SelectionType   string           `json:"selection_type"`
	Identifiers     []DistributionID `json:"identifiers,omitempty"`
	PublisherDomain string           `json:"publisher_domain,omitempty"`
	CollectionIDs   []string         `json:"collection_ids,omitempty"`
	Genres          []string         `json:"genres,omitempty"`
	GenreTaxonomy   string           `json:"genre_taxonomy,omitempty"`
}

// ByDistributionIDs creates a source that selects collections by platform-independent identifiers.
func ByDistributionIDs(ids []DistributionID) BaseCollectionSource {
	return BaseCollectionSource{
		SelectionType: "distribution_ids",
		Identifiers:   ids,
	}
}

// ByPublisherCollections creates a source that selects specific collections within a publisher.
func ByPublisherCollections(domain string, collectionIDs []string) BaseCollectionSource {
	return BaseCollectionSource{
		SelectionType:   "publisher_collections",
		PublisherDomain: domain,
		CollectionIDs:   collectionIDs,
	}
}

// ByPublisherGenres creates a source that selects collections from a publisher by genre.
func ByPublisherGenres(domain string, genres []string, taxonomy string) BaseCollectionSource {
	return BaseCollectionSource{
		SelectionType:   "publisher_genres",
		PublisherDomain: domain,
		Genres:          genres,
		GenreTaxonomy:   taxonomy,
	}
}

// DistributionID is a platform-independent identifier for cross-publisher matching.
type DistributionID struct {
	Type  string `json:"type"`
	Value string `json:"value"`
}

// CollectionListFilters dynamically modify a collection list when resolved.
// Include filters are allowlists; exclude filters are blocklists.
// When both are present, include is applied first, then exclude narrows further.
type CollectionListFilters struct {
	ContentRatingsExclude  []ContentRating  `json:"content_ratings_exclude,omitempty"`
	ContentRatingsInclude  []ContentRating  `json:"content_ratings_include,omitempty"`
	GenresExclude          []string         `json:"genres_exclude,omitempty"`
	GenresInclude          []string         `json:"genres_include,omitempty"`
	GenreTaxonomy          string           `json:"genre_taxonomy,omitempty"`
	Kinds                  []string         `json:"kinds,omitempty"`
	ExcludeDistributionIDs []DistributionID `json:"exclude_distribution_ids,omitempty"`
	ProductionQuality      []string         `json:"production_quality,omitempty"`
}

// ContentRating is a content advisory rating using a specified rating system.
type ContentRating struct {
	System string `json:"system"`
	Rating string `json:"rating"`
}

// ResolvedCollection is a single collection entry in a get_collection_list response.
//
// PublisherDomain and CollectionID together identify the collection. A seller
// should return both whenever it knows them.
type ResolvedCollection struct {
	CollectionRID   string           `json:"collection_rid,omitempty"`
	PublisherDomain string           `json:"publisher_domain,omitempty"`
	CollectionID    string           `json:"collection_id,omitempty"`
	Name            string           `json:"name"`
	DistributionIDs []DistributionID `json:"distribution_ids,omitempty"`
	ContentRating   *ContentRating   `json:"content_rating,omitempty"`
	Genre           []string         `json:"genre,omitempty"`
	GenreTaxonomy   string           `json:"genre_taxonomy,omitempty"`
	Kind            string           `json:"kind,omitempty"`
}

// CollectionPagination has higher limits than standard pagination
// because collection lists can contain thousands of entries.
type CollectionPagination struct {
	MaxResults int    `json:"max_results,omitempty"` // 1-10000, default 1000
	Cursor     string `json:"cursor,omitempty"`
}

// --- Business terms ---

// Duration is a time duration expressed as an interval and unit.
type Duration struct {
	Interval int    `json:"interval"`
	Unit     string `json:"unit"` // "seconds", "minutes", "hours", "days", "campaign"
}

// CancellationPolicy declares cancellation terms for a product.
type CancellationPolicy struct {
	NoticePeriod    Duration        `json:"notice_period"`
	CancellationFee CancellationFee `json:"cancellation_fee"`
}

// CancellationFee describes the fee charged for insufficient cancellation notice.
type CancellationFee struct {
	Type   string  `json:"type"` // "percent_remaining", "full_commitment", "fixed_fee", "none"
	Rate   float64 `json:"rate,omitempty"`
	Amount float64 `json:"amount,omitempty"`
}

// MarshalJSON encodes the fee as encoding/json does, except that the property
// the schema requires for the fee type is always written, zero included: rate
// for "percent_remaining" and amount for "fixed_fee". Without it omitempty
// dropped a zero, and the schema rejects the result as missing the property.
// The other property and every other type value encode as before.
func (f CancellationFee) MarshalJSON() ([]byte, error) {
	switch f.Type {
	case "percent_remaining":
		return json.Marshal(struct {
			Type   string  `json:"type"`
			Rate   float64 `json:"rate"`
			Amount float64 `json:"amount,omitempty"`
		}{f.Type, f.Rate, f.Amount})
	case "fixed_fee":
		return json.Marshal(struct {
			Type   string  `json:"type"`
			Rate   float64 `json:"rate,omitempty"`
			Amount float64 `json:"amount"`
		}{f.Type, f.Rate, f.Amount})
	}
	type noMethod CancellationFee

	return json.Marshal(noMethod(f))
}

// CollectionListRef references an externally managed collection list.
type CollectionListRef struct {
	AgentURL  string `json:"agent_url"`
	ListID    string `json:"list_id"`
	AuthToken string `json:"auth_token,omitempty"`
}

// CreativeConsumption reports consumption metrics from paid creative generation.
type CreativeConsumption struct {
	Tokens          int     `json:"tokens,omitempty"`
	ImagesGenerated int     `json:"images_generated,omitempty"`
	Renders         int     `json:"renders,omitempty"`
	DurationSeconds float64 `json:"duration_seconds,omitempty"`
}

// IndustryIdentifier is an industry-standard creative identifier (Ad-ID, ISCI, etc.).
type IndustryIdentifier struct {
	Type  string `json:"type"`
	Value string `json:"value"`
}

// MeasurementTerms declares billing measurement and makegood terms.
type MeasurementTerms struct {
	BillingMeasurement *BillingMeasurement `json:"billing_measurement,omitempty"`
	MakegoodPolicy     *MakegoodPolicy     `json:"makegood_policy,omitempty"`
}

// BillingMeasurement identifies the vendor whose measurement is authoritative for invoicing.
type BillingMeasurement struct {
	Vendor                    *BrandReference `json:"vendor"`
	MaxVariancePercent        float64         `json:"max_variance_percent,omitempty"`
	MeasurementWindow         string          `json:"measurement_window,omitempty"`
	FinalizationDeadlineHours *int            `json:"finalization_deadline_hours,omitempty"` // a pointer so an explicit 0 (final record due at window close) survives omitempty
}

// MakegoodPolicy declares available remedies when a threshold is breached.
type MakegoodPolicy struct {
	AvailableRemedies []string `json:"available_remedies"`
}

// MeasurementWindow defines a measurement maturation window for broadcast TV.
type MeasurementWindow struct {
	WindowID                 string `json:"window_id"`
	Description              string `json:"description,omitempty"`
	DurationDays             int    `json:"duration_days"`
	ExpectedAvailabilityDays int    `json:"expected_availability_days,omitempty"`
	IsGuaranteeBasis         *bool  `json:"is_guarantee_basis,omitempty"`
}

// PerformanceStandard defines a rate threshold for a performance metric.
type PerformanceStandard struct {
	Metric    string          `json:"metric"`
	Threshold float64         `json:"threshold"`
	Standard  string          `json:"standard,omitempty"`
	Vendor    *BrandReference `json:"vendor"`
}

// VendorPricingOption wires the vendor-pricing-option.json schema — a
// pricing_option_id wrapper around the signal-pricing.json oneOf. Discriminated
// by Model: cpm, percent_of_media, flat_fee, per_unit, custom. Custom pricing
// requires Description + Metadata; buyers should route it through operator
// review rather than auto-selecting. PricingOptionID is the wrapper field,
// not part of the oneOf.
//
// Go cannot express JSON Schema oneOf at the type level, so required-field
// enforcement per variant is deferred to the schema validator; omitempty on
// numeric fields means legitimate zero values (e.g. CPM: 0) do not round-trip.
type VendorPricingOption struct {
	PricingOptionID              string         `json:"pricing_option_id"`
	Model                        string         `json:"model"`
	CPM                          float64        `json:"cpm,omitempty"`
	Percent                      float64        `json:"percent,omitempty"`
	MaxCPM                       float64        `json:"max_cpm,omitempty"`
	Amount                       float64        `json:"amount,omitempty"`
	Period                       string         `json:"period,omitempty"`
	Unit                         string         `json:"unit,omitempty"`
	UnitPrice                    float64        `json:"unit_price,omitempty"`
	Description                  string         `json:"description,omitempty"`
	Metadata                     map[string]any `json:"metadata,omitempty"`
	Currency                     string         `json:"currency,omitempty"`
	AppliesToOutputFormatIDs     []FormatRef    `json:"applies_to_output_format_ids,omitempty"`
	AppliesToOutputCapabilityIDs []string       `json:"applies_to_output_capability_ids,omitempty"`
	Ext                          any            `json:"ext,omitempty"`
}

// --- Reliable Reporting consumer status ---

// ReportingConsumerStatusPeriod is the expected half-open reporting period.
type ReportingConsumerStatusPeriod struct {
	Start          string `json:"start"`
	End            string `json:"end"`
	SourceTimezone string `json:"source_timezone"`
}

// ReportingConsumerStatus is one immutable consumer statement about whether
// required reporting for an expected configuration period was consumed.
type ReportingConsumerStatus struct {
	ReportingStatusID             string                        `json:"reporting_status_id"`
	SupersedesReportingStatusID   string                        `json:"supersedes_reporting_status_id,omitempty"`
	DeliveryConfigID              string                        `json:"delivery_config_id"`
	DeliveryConfigVersion         int                           `json:"delivery_config_version"`
	ReportDefinitionID            string                        `json:"report_definition_id"`
	Period                        ReportingConsumerStatusPeriod `json:"period"`
	ReportingObligationID         string                        `json:"reporting_obligation_id,omitempty"`
	ReportingRevisionID           string                        `json:"reporting_revision_id,omitempty"`
	ObservedRevisionContentSHA256 string                        `json:"observed_revision_content_sha256,omitempty"`
	ConsumerStatus                string                        `json:"consumer_status"`
	StatusAsOf                    string                        `json:"status_as_of"`
	MismatchCode                  string                        `json:"mismatch_code,omitempty"`
	FailureCode                   string                        `json:"failure_code,omitempty"`
	ConsumerCommitRef             string                        `json:"consumer_commit_ref,omitempty"`
	SellerLedgerSnapshotID        string                        `json:"seller_ledger_snapshot_id,omitempty"`
	SellerLedgerAsOf              string                        `json:"seller_ledger_as_of,omitempty"`
	RecordedAt                    string                        `json:"recorded_at,omitempty"`
	OfferingID                    string                        `json:"offering_id,omitempty"`
}

// ReportingStatusResult is one entry in the sync_reporting_status response.
type ReportingStatusResult struct {
	Result            string                   `json:"result"`
	ConsumerStatus    *ReportingConsumerStatus `json:"consumer_status,omitempty"`
	ReportingStatusID string                   `json:"reporting_status_id,omitempty"`
	Errors            []AdcpError              `json:"errors,omitempty"`
}

// ReportingStatusRecordedResult builds a "recorded" result.
func ReportingStatusRecordedResult(status ReportingConsumerStatus) ReportingStatusResult {
	return ReportingStatusResult{Result: "recorded", ConsumerStatus: &status}
}

// ReportingStatusUnchangedResult builds an "unchanged" result (idempotent replay).
func ReportingStatusUnchangedResult(status ReportingConsumerStatus) ReportingStatusResult {
	return ReportingStatusResult{Result: "unchanged", ConsumerStatus: &status}
}

// ReportingStatusFailedResult builds a "failed" result.
func ReportingStatusFailedResult(statusID string, errors ...AdcpError) ReportingStatusResult {
	return ReportingStatusResult{Result: "failed", ReportingStatusID: statusID, Errors: errors}
}

// --- Reliable Reporting receipts (buyer reconciler) ---

// ReportingReceipt is a consumer acceptance/rejection of a reporting
// revision materialization.
type ReportingReceipt struct {
	ReportingReceiptID             string   `json:"reporting_receipt_id"`
	ReportingObligationID          string   `json:"reporting_obligation_id"`
	ReportingRevisionID            string   `json:"reporting_revision_id"`
	ReportingMaterializationID     string   `json:"reporting_materialization_id,omitempty"`
	SupersedesReportingReceiptID   string   `json:"supersedes_reporting_receipt_id,omitempty"`
	Status                         string   `json:"status"`
	VerificationProfile            string   `json:"verification_profile,omitempty"`
	ObservedRowCount               *int     `json:"observed_row_count,omitempty"`
	ObservedCanonicalContentDigest string   `json:"observed_canonical_content_digest,omitempty"`
	ObservedManifestSHA256         string   `json:"observed_manifest_sha256,omitempty"`
	ObservedNativeVersionRef       string   `json:"observed_native_version_ref,omitempty"`
	ConsumerCommitRef              string   `json:"consumer_commit_ref,omitempty"`
	RejectionCodes                 []string `json:"rejection_codes,omitempty"`
	ObservedAt                     string   `json:"observed_at"`
	ReceivedAt                     string   `json:"received_at,omitempty"`
}

// ReportingAdjustmentReceipt is a consumer acceptance/rejection of a
// post-official adjustment.
type ReportingAdjustmentReceipt struct {
	ReportingReceiptID           string   `json:"reporting_receipt_id"`
	ReportingAdjustmentID        string   `json:"reporting_adjustment_id"`
	AdjustsReportingRevisionID   string   `json:"adjusts_reporting_revision_id"`
	SupersedesReportingReceiptID string   `json:"supersedes_reporting_receipt_id,omitempty"`
	Status                       string   `json:"status"`
	ObservedAdjustmentSHA256     string   `json:"observed_adjustment_sha256"`
	RejectionCodes               []string `json:"rejection_codes,omitempty"`
	ObservedAt                   string   `json:"observed_at"`
	ReceivedAt                   string   `json:"received_at,omitempty"`
}

// ReportingReceiptResult is one entry in sync_reporting_receipts response.
type ReportingReceiptResult struct {
	Result             string                      `json:"result"`
	Receipt            *ReportingReceipt           `json:"receipt,omitempty"`
	AdjustmentReceipt  *ReportingAdjustmentReceipt `json:"adjustment_receipt,omitempty"`
	ReportingReceiptID string                      `json:"reporting_receipt_id,omitempty"`
	Errors             []AdcpError                 `json:"errors,omitempty"`
}

// ReportingReceiptRecordedResult builds a "recorded" receipt result.
func ReportingReceiptRecordedResult(receipt ReportingReceipt) ReportingReceiptResult {
	return ReportingReceiptResult{Result: "recorded", Receipt: &receipt}
}

// ReportingReceiptUnchangedResult builds an "unchanged" receipt result.
func ReportingReceiptUnchangedResult(receipt ReportingReceipt) ReportingReceiptResult {
	return ReportingReceiptResult{Result: "unchanged", Receipt: &receipt}
}

// ReportingAdjustmentReceiptRecordedResult builds a "recorded" adjustment receipt result.
func ReportingAdjustmentReceiptRecordedResult(receipt ReportingAdjustmentReceipt) ReportingReceiptResult {
	return ReportingReceiptResult{Result: "recorded", AdjustmentReceipt: &receipt}
}

// ReportingAdjustmentReceiptUnchangedResult builds an "unchanged" adjustment receipt result.
func ReportingAdjustmentReceiptUnchangedResult(receipt ReportingAdjustmentReceipt) ReportingReceiptResult {
	return ReportingReceiptResult{Result: "unchanged", AdjustmentReceipt: &receipt}
}

// ReportingReceiptFailedResult builds a "failed" receipt result.
func ReportingReceiptFailedResult(receiptID string, errors ...AdcpError) ReportingReceiptResult {
	return ReportingReceiptResult{Result: "failed", ReportingReceiptID: receiptID, Errors: errors}
}

// ValidateInputWarning is a non-blocking validate_input observation. The schema
// gives warnings "the same item shape as violations": `rule` and `field` are
// required, `expected` and `predicted` optional. It takes the violation shape
// the schema names, which also carries `retry_with`, so a caller that reads
// `retry_with` from a warning keeps compiling. Decoding is therefore stricter
// than the warnings schema alone: a non-string `field` or a non-object
// `retry_with`, which that schema leaves untyped or undeclared, is rejected as
// it is for a violation.
type ValidateInputWarning ValidateInputViolation
