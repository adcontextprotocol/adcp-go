#!/usr/bin/env python3
"""Generate Go types from AdCP JSON schemas.

Usage:
    python3 generate.py > ../types_gen.go

Reads all JSON schemas from the current directory (downloaded from
adcontextprotocol/adcp/static/schemas/source/) and generates Go structs
with proper json tags matching the wire format.
"""

import argparse
import contextlib
import io
import json
import re
import subprocess
import sys
import textwrap
from pathlib import Path
from collections import OrderedDict

SCRIPT_DIR = Path(__file__).resolve().parent
SCHEMA_RESOLUTION_ERRORS = (
    OSError,
    json.JSONDecodeError,
    KeyError,
    ValueError,
    IndexError,
    TypeError,
)

# Types that exist in hand-written files or will be generated.
# $ref targets not in this set get replaced with `any`.
#
# To remove a type from this list: the hand-written definition in types.go
# (or inputs.go, etc.) must be deleted first, then the generator will emit
# the type from its JSON schema. Types remain here when:
#   - schema is oneOf with union fields that need hand-written flattening
#   - type is an inline response-item with no standalone schema file
#   - generator cannot produce the shape we want (nested inline arrays)
#   - type has attached methods or helpers
KNOWN_TYPES = {
    # Inline response items / nested shapes — no standalone schema file
    'CapabilitiesData', 'ADCPVersion', 'BrandReference', 'AccountReference',
    'AccountResult', 'AccountSetup', 'GovernanceResult', 'GovernanceAccount',
    'GovernanceAgent', 'ProductsData',
    'MediaBuyListItem', 'MediaBuyData', 'MediaBuyHistoryEntry',
    'PackageStatus', 'PackageCreativeApproval', 'PackageSnapshot',
    'DeliveryData', 'ReportingPeriod',
    'Render', 'AssetSlot', 'CreativeResult', 'CreativeListItem', 'PreviewResult',
    'Preview', 'PreviewRender', 'BuildCreativeResult', 'SignalID',
    'SignalPricing', 'ActivationKey', 'CatalogResult',
    'EventSourceResult', 'LogEventResult',
    'CheckGovernanceCondition',
    # validate_input warning items share the violation shape, which carries
    # retry_with as well; hand-written in types.go.
    'ValidateInputWarning',
    # oneOf schemas — hand-writing flattens the union into a single struct with
    # all variant fields.
    'PricingOption', 'Deployment', 'PublisherPropertySelector',
    'ReportingConsumerStatus', 'ReportingConsumerStatusPeriod',
    'ReportingStatusResult',
    'ReportingReceipt', 'ReportingAdjustmentReceipt', 'ReportingReceiptResult',
    'OptimizationGoal',
    'OptimizationGoalCostPerTarget', 'OptimizationGoalThresholdRateTarget',
    'OptimizationGoalPerAdSpendTarget', 'OptimizationGoalMaximizeValueTarget',
    # From inputs.go (hand-written types that need custom Go code)
    'EmptyInput',
    'AccountInput', 'GovernanceAccountInput',
    'CreativeInput', 'SyncCreativeAssignment',
    'CatalogInput', 'EventSourceInput', 'DestinationInput',
    'CreativeFilters', 'SignalFilters',
    # From errors.go
    'Error', 'ErrorOptions',
    # From responses.go
    'SyncCreativesResponse', 'SyncAccountsResponse', 'GovernanceResponse',
    'ListCreativesResponse', 'PreviewCreativeResponse', 'BuildCreativeResponse',
    'CreativeFormatsResponse', 'SignalsResponse', 'ActivateSignalResponse',
    'SyncCatalogsResponse', 'SyncEventSourcesResponse', 'LogEventResponse',
    'PerformanceFeedbackResponse',
    # From testcontroller.go
    'TestControllerStore', 'StateTransition', 'SimulateDeliveryParams',
    'ReportedSpend', 'SimulateBudgetParams', 'SimulationResult',
    'TestControllerError',
    # Collection domain (from types.go)
    'CollectionList', 'CollectionListFilters', 'BaseCollectionSource',
    'DistributionID', 'ContentRating', 'ResolvedCollection',
    'CollectionPagination',
    # Collection response names (conflict with response builder funcs in responses.go)
    'CreateCollectionListResponse', 'GetCollectionListResponse',
    'UpdateCollectionListResponse', 'DeleteCollectionListResponse',
    'ListCollectionListsResponse',
    # New core types (from types.go)
    'Duration', 'CancellationPolicy', 'CancellationFee',
    'CollectionListRef', 'CreativeAssignment', 'CreativeConsumption', 'IndustryIdentifier',
    'MeasurementTerms', 'BillingMeasurement', 'MakegoodPolicy',
    'MeasurementWindow', 'PerformanceStandard', 'VendorPricingOption',
    # Hand-written in types.go; listed here so $ref resolution uses the typed name.
    'AttributionWindow',
    # 3.0 capability blocks (hand-written in types.go)
    'IdempotencyCaps', 'AccountCapabilities', 'MediaBuyCapabilities',
    'MediaBuyExecution', 'TrustedMatchCaps', 'CreativeSpecsCaps',
    'TargetingCaps', 'GeoMetrosCaps', 'GeoPostalAreasCaps',
    'GeoProximityCaps', 'AgeRestrictionCaps', 'KeywordMatchCaps',
    'AudienceTargetingCaps', 'MatchingLatencyRange', 'ConversionTrackingCaps',
    'AttributionWindowOption', 'ContentStandardsCaps', 'PortfolioCaps',
    'SignalsCapabilities', 'GovernanceCapabilities', 'GovernanceFeature',
    'FeatureRange', 'SICapabilities', 'SIEndpoint', 'SITransport',
    'BrandCapabilities', 'CreativeCapabilities', 'RequestSigningCapabilities',
    'WebhookSigningCapabilities', 'IdentityCapabilities', 'IdentityKeyOrigins',
    'IdentityCompromiseNotification', 'ComplianceTestingCapabilities',
    # Governance plan types (from governance_types.go) — the plans array
    # in sync-plans-request.json is an inline nested object, not a $ref,
    # so the generator cannot produce these on its own.
    'Plan', 'PlanBudget', 'PlanBudgetAllocation', 'PlanFlight',
    'PlanChannels', 'PlanChannelMixTarget', 'PlanDelegation',
    'PlanDelegationBudget', 'PlanPortfolio', 'PlanPortfolioBudgetCap',
    'HumanOverride', 'DataSubjectContestation',
    # brand-ref.json's open inline brand_kit_override and its colors object;
    # hand-written next to BrandReference in types.go.
    'BrandKitOverride', 'BrandKitOverrideColors',
    # preview-render.json's open inline embedding object and the renderer
    # metadata it references; hand-written next to PreviewRender in types.go.
    'PreviewEmbedding', 'PreviewRendererMetadata',
    # The authentication object of the sync_governance request's governance
    # agent; hand-written next to GovernanceAgent in types.go.
    'GovernanceAgentAuthentication',
}

# Schemas we want to generate Go types for (request/response pairs for each tool)
TOOL_SCHEMAS = [
    # Protocol
    "protocol/get-adcp-capabilities-request.json",
    "protocol/get-adcp-capabilities-response.json",
    # Account
    "account/sync-accounts-request.json",
    "account/sync-accounts-response.json",
    "account/sync-governance-request.json",
    "account/sync-governance-response.json",
    "account/list-accounts-request.json",
    "account/list-accounts-response.json",
    "account/report-usage-request.json",
    "account/report-usage-response.json",
    # Media buy
    "media-buy/get-products-request.json",
    "media-buy/get-products-response.json",
    "media-buy/list-products-request.json",
    "media-buy/list-products-response.json",
    "media-buy/create-media-buy-request.json",
    "media-buy/create-media-buy-response.json",
    "media-buy/update-media-buy-request.json",
    "media-buy/request-proposals-request.json",
    "media-buy/request-proposals-response.json",
    "media-buy/decline-proposals-request.json",
    "media-buy/decline-proposals-response.json",
    "media-buy/get-media-buys-request.json",
    "media-buy/get-media-buys-response.json",
    "media-buy/get-media-buy-delivery-request.json",
    "media-buy/get-media-buy-delivery-response.json",
    "media-buy/list-creative-formats-request.json",
    "media-buy/list-creative-formats-response.json",
    "media-buy/sync-catalogs-request.json",
    "media-buy/sync-catalogs-response.json",
    "media-buy/sync-event-sources-request.json",
    "media-buy/sync-event-sources-response.json",
    "media-buy/log-event-request.json",
    "media-buy/log-event-response.json",
    "media-buy/provide-performance-feedback-request.json",
    "media-buy/provide-performance-feedback-response.json",
    "media-buy/build-creative-request.json",
    "media-buy/build-creative-response.json",
    "media-buy/refine-proposals-request.json",
    "media-buy/refine-proposals-response.json",
    "media-buy/accept-proposal-request.json",
    "media-buy/accept-proposal-response.json",
    "media-buy/buy-products-request.json",
    "media-buy/buy-products-response.json",
    "media-buy/control-media-buy-request.json",
    "media-buy/control-media-buy-response.json",
    # Reporting
    "media-buy/sync-reporting-status-request.json",
    "media-buy/sync-reporting-status-response.json",
    "media-buy/sync-reporting-receipts-request.json",
    "media-buy/sync-reporting-receipts-response.json",
    # Creative
    "creative/sync-creatives-request.json",
    "creative/sync-creatives-response.json",
    "creative/list-creatives-request.json",
    "creative/list-creatives-response.json",
    "creative/preview-creative-request.json",
    "creative/preview-creative-response.json",
    "creative/list-creative-formats-request.json",
    "creative/list-creative-formats-response.json",
    "creative/validate-input-request.json",
    "creative/validate-input-response.json",
    # Signals
    "signals/get-signals-request.json",
    "signals/get-signals-response.json",
    "signals/activate-signal-request.json",
    "signals/activate-signal-response.json",
    # Compliance
    "compliance/comply-test-controller-request.json",
    "compliance/comply-test-controller-response.json",
    # Governance
    "governance/sync-plans-request.json",
    "governance/sync-plans-response.json",
    "governance/check-governance-request.json",
    "governance/check-governance-response.json",
    "governance/report-plan-outcome-request.json",
    "governance/report-plan-outcome-response.json",
    "governance/get-plan-audit-logs-request.json",
    "governance/get-plan-audit-logs-response.json",
    # Collection
    "collection/create-collection-list-request.json",
    "collection/create-collection-list-response.json",
    "collection/get-collection-list-request.json",
    "collection/get-collection-list-response.json",
    "collection/update-collection-list-request.json",
    "collection/update-collection-list-response.json",
    "collection/delete-collection-list-request.json",
    "collection/delete-collection-list-response.json",
    "collection/list-collection-lists-request.json",
    "collection/list-collection-lists-response.json",
]

# Webhook payload schemas. PR adcontextprotocol/adcp#2417 made `idempotency_key`
# a required field on every webhook payload so receivers have a single canonical
# dedup field. Generating these types makes that field a typed `string` at the
# source level, not `any`.
WEBHOOK_SCHEMAS = [
    "core/mcp-webhook-payload.json",
    "collection/collection-list-changed-webhook.json",
    "property/property-list-changed-webhook.json",
    "content-standards/artifact-webhook-payload.json",
    "brand/revocation-notification.json",
]

# Core types that tools reference via $ref
CORE_SCHEMAS = [
    "governance/policy-entry.json",
    "governance/policy-category-definition.json",
    "governance/audience-constraints.json",
    "core/audience-selector.json",
    "core/product.json",
    "core/product-filters.json",
    "core/product-offer-filters.json",
    "core/canonical-media-buy-features.json",
    "core/product-audience-evidence-requirements.json",
    "core/data-provider-signal-selector.json",
    "core/placement.json",
    "core/delivery-forecast.json",
    "core/forecast-point.json",
    "core/forecast-range.json",
    "core/proposal.json",
    "core/canonical-proposal.json",
    "core/canonical-product.json",
    "core/placement-ref.json",
    "core/product-format-declaration.json",
    "core/media-buy-available-action.json",
    "core/product-signal-targeting-option.json",
    "core/postal-area.json",
    "core/product-allocation.json",
    "core/insertion-order.json",
    "core/outcome-measurement.json",
    "core/reporting-capabilities.json",
    "core/geo-breakdown-support.json",
    "core/creative-policy.json",
    "core/measurement-readiness.json",
    "core/diagnostic-issue.json",
    "core/collection-selector.json",
    "core/package.json",
    "core/optimization-goal.json",
    "pricing-options/price-breakdown.json",
    "core/media-buy.json",
    "core/pricing-option.json",
    "core/format.json",
    "core/format-id.json",
    "core/creative-asset.json",
    "core/creative-manifest.json",
    "core/provenance.json",
    "core/deployment.json",
    "core/destination.json",
    "core/activation-key.json",
    "core/signal-definition.json",
    "core/signal-coverage-forecast.json",
    "core/signal-id.json",
    "core/signal-targeting.json",
    "core/signal-pricing-option.json",
    "core/signal-pricing.json",
    "core/delivery-metrics.json",
    "core/account.json",
    "core/account-ref.json",
    "core/targeting.json",
    "core/context.json",
    "core/version-envelope.json",
    "core/ext.json",
    "core/error.json",
    "core/pagination-response.json",
    "core/pagination-request.json",
    "core/catalog.json",
    "core/catalog-field-mapping.json",
    "core/event.json",
    "core/event-custom-data.json",
    "core/performance-feedback.json",
    "core/creative-brief.json",
    "core/reference-asset.json",
    "core/business-entity.json",
    "core/cancellation-policy.json",
    "core/collection-list-ref.json",
    "core/creative-consumption.json",
    "core/datetime-range.json",
    "core/daypart-target.json",
    "core/frequency-cap.json",
    "core/industry-identifier.json",
    "core/measurement-terms.json",
    "core/measurement-window.json",
    "core/planned-delivery.json",
    "core/performance-standard.json",
    "core/property-list-ref.json",
    "core/push-notification-config.json",
    "core/reporting-webhook.json",
    "core/rights-constraint.json",
    "core/user-match.json",
    "core/vendor-pricing-option.json",
    "core/content-rating.json",
    "core/installment.json",
    "core/special.json",
    "core/talent.json",
    "content-standards/artifact.json",
    "core/ad-inventory-config.json",
    "core/account-authorization.json",
    "core/committed-metric.json",
    "core/installment-deadlines.json",
    "core/material-deadline.json",
    "core/duration.json",
    "creative/audit-observation.json",
    "core/hold-policy.json",
    "core/audience-source.json",
    "core/dooh-inventory-summary.json",
    "core/canonical-installment.json",
    "core/vendor-metric-provenance.json",
    "core/installment-change-set.json",
    "core/installment-change.json",
    "core/business-calendar.json",
    "core/account-request-record.json",
    "core/response-collection.json",
    "core/opportunity-context.json",
    "core/canonical-installment-ref.json",
    "core/collection-distribution.json",
    "core/deadline-policy.json",
    "core/assets/published-post-asset.json",
]

# Schemas that are not standalone tool requests/responses, but are important
# SDK input shapes referenced by tool schemas.
SUPPORT_SCHEMAS = [
    "creative/validate-input-result.json",
    "media-buy/package-request.json",
    "media-buy/package-update.json",
    "media-buy/package-control.json",
    "media-buy/proposal-refinement.json",
    "media-buy/proposal-budget-constraint.json",
    "media-buy/product-discovery-criteria.json",
    "core/signal-ref.json",
    "core/delivery-metric-aggregate.json",
    "core/account-with-authorization.json",
    "core/missing-metric.json",
]

# Named types generated from inline JSON Schema pointers. This is the first step
# toward making the Go SDK generator own composed/nested shapes instead of
# relying on hand-written approximations.
INLINE_SCHEMA_TYPES = OrderedDict([
    (
        "RefinementConstraints",
        "media-buy/proposal-refinement.json#/properties/constraints",
    ),
    (
        "CPMConstraint",
        "media-buy/proposal-refinement.json#/properties/constraints/properties/cpm",
    ),
    (
        "ImpressionsConstraint",
        "media-buy/proposal-refinement.json#/properties/constraints/properties/impressions",
    ),
    (
        "FlightConstraint",
        "media-buy/proposal-refinement.json#/properties/constraints/properties/flight",
    ),
    (
        "AlternativesRequest",
        "media-buy/proposal-refinement.json#/properties/alternatives",
    ),
    (
        "RefinementResult",
        "media-buy/refine-proposals-response.json#/properties/results/items",
    ),
    (
        "RefinementCapability",
        "protocol/get-adcp-capabilities-response.json#/properties/media_buy/properties/proposal_refinement",
    ),
    (
        "ForecastPointDimension",
        "core/forecast-point-dimensions.json#/items",
    ),
    (
        "ReachWindow",
        "core/delivery-metrics.json#/properties/reach_window",
    ),
    (
        "MetricQualifier",
        "core/committed-metric.json#/oneOf/0/properties/qualifier",
    ),
    (
        "RequestedCommittedMetric",
        "media-buy/package-request.json#/properties/committed_metrics/items",
    ),
    (
        "ForecastViewability",
        "core/forecast-point.json#/properties/viewability",
    ),
    (
        "ReportingVendorMetric",
        "core/reporting-capabilities.json#/properties/vendor_metrics/items",
    ),
    (
        "RequiredVendorMetric",
        "core/product-filters.json#/properties/required_vendor_metrics/items",
    ),
    (
        "CreativeProvenanceRequirements",
        "core/creative-policy.json#/properties/provenance_requirements",
    ),
    (
        "CreativeAcceptedVerifier",
        "core/creative-policy.json#/properties/accepted_verifiers/items",
    ),
    (
        "ProvenanceEmbeddedProvenance",
        "core/provenance.json#/properties/embedded_provenance/items",
    ),
    (
        "ProvenanceWatermark",
        "core/provenance.json#/properties/watermarks/items",
    ),
    (
        "ProvenanceVerifyAgent",
        "core/provenance.json#/properties/embedded_provenance/items/properties/verify_agent",
    ),
    (
        "SignalTaxonomy",
        "core/signal-definition.json#/properties/taxonomy",
    ),
    (
        "SignalTaxonomyValue",
        "core/signal-definition.json#/properties/taxonomy/properties/values/items",
    ),
    (
        "SignalTaxonomyValueMapping",
        "core/signal-definition.json#/properties/taxonomy/properties/value_mappings/items",
    ),
    (
        "SignalOnboarder",
        "core/signal-definition.json#/properties/onboarder",
    ),
    (
        "SignalModeling",
        "core/signal-definition.json#/properties/modeling",
    ),
    (
        "SignalModelingSeedSource",
        "core/signal-definition.json#/properties/modeling/properties/seed_source",
    ),
    (
        "SignalModelingDisclosure",
        "core/signal-modeling-disclosure.json",
    ),
    (
        "SignalModelingDisclosureJurisdiction",
        "core/signal-modeling-disclosure.json#/properties/jurisdictions/items",
    ),
    (
        "SignalDataSubjectRights",
        "core/signal-definition.json#/properties/data_subject_rights",
    ),
    (
        "SignalDataSubjectRightsChannel",
        "core/signal-definition.json#/properties/data_subject_rights/properties/channels/items",
    ),
    (
        "DeliveryWindow",
        "media-buy/get-media-buy-delivery-response.json"
        "#/properties/media_buy_deliveries/items/properties/windows/items",
    ),
    (
        "DeliveryWindowPackage",
        "media-buy/get-media-buy-delivery-response.json"
        "#/properties/media_buy_deliveries/items/properties/windows/items/properties/by_package/items",
    ),
    (
        "ProductCardSpecification",
        "core/product.json#/properties/product_card_detailed/properties/specifications/items",
    ),
    (
        "GetProductsFilterDiagnostics",
        "media-buy/get-products-response.json#/properties/filter_diagnostics",
    ),
    (
        "GetProductsRefineItem",
        "media-buy/get-products-request.json#/properties/refine/items",
    ),
    (
        "GetProductsRefinementAppliedItem",
        "media-buy/get-products-response.json#/properties/refinement_applied/items",
    ),
    (
        "FilterExclusionDiagnostic",
        "media-buy/get-products-response.json"
        "#/properties/filter_diagnostics/properties/excluded_by/additionalProperties",
    ),
    (
        "CapabilitiesWholesaleFeedVersioning",
        "protocol/get-adcp-capabilities-response.json#/properties/wholesale_feed_versioning",
    ),
    (
        "CapabilitiesWholesaleFeedWebhooks",
        "protocol/get-adcp-capabilities-response.json#/properties/wholesale_feed_webhooks",
    ),
    (
        "GetSignalsIncompleteItem",
        "signals/get-signals-response.json#/properties/incomplete/items",
    ),
    (
        "GetSignalsResponseSignal",
        "signals/get-signals-response.json#/properties/signals/items",
    ),
    (
        "SignalCoverageForecastScope",
        "core/signal-coverage-forecast.json#/properties/scope",
    ),
    (
        "ArtifactWebhookArtifact",
        "content-standards/artifact-webhook-payload.json#/properties/artifacts/items",
    ),
    (
        "ArtifactMetadata",
        "content-standards/artifact.json#/properties/metadata",
    ),
    (
        "ArtifactIdentifiers",
        "content-standards/artifact.json#/properties/identifiers",
    ),
    (
        "AuditObservationDetails",
        "creative/audit-observation.json#/properties/details",
    ),
    (
        "AuditObservationClaimedValue",
        "creative/audit-observation.json#/properties/details/properties/claimed_value",
    ),
    (
        "UpstreamRecordedCall",
        "compliance/comply-test-controller-response.json#/oneOf/6/properties/recorded_calls/items",
    ),
    (
        "IdentifierMatchProof",
        "compliance/comply-test-controller-response.json"
        "#/oneOf/6/properties/recorded_calls/items/properties/identifier_match_proofs/items",
    ),
    (
        "KeywordTargetUpdate",
        "media-buy/package-update.json#/properties/keyword_targets_add/items",
    ),
    (
        "KeywordTargetRef",
        "media-buy/package-update.json#/properties/keyword_targets_remove/items",
    ),
    (
        "DeliveryAggregatedTotals",
        "media-buy/get-media-buy-delivery-response.json"
        "#/properties/aggregated_totals",
    ),
    (
        "MediaBuyDeliveryTotals",
        "media-buy/get-media-buy-delivery-response.json"
        "#/properties/media_buy_deliveries/items/properties/totals",
    ),
    (
        "MediaBuyDelivery",
        "media-buy/get-media-buy-delivery-response.json"
        "#/properties/media_buy_deliveries/items",
    ),
    (
        "PackageDelivery",
        "media-buy/get-media-buy-delivery-response.json"
        "#/properties/media_buy_deliveries/items/properties/by_package/items",
    ),
    (
        "ProductDeliveryMeasurement",
        "core/product.json#/properties/delivery_measurement",
    ),
    (
        "ProductCatalogMatch",
        "core/product.json#/properties/catalog_match",
    ),
    (
        "AccountCreditLimit",
        "core/account.json#/properties/credit_limit",
    ),
    (
        "AccountGovernanceAgent",
        "core/account.json#/properties/governance_agents/items",
    ),
    (
        "ReportingBucket",
        "core/account.json#/properties/reporting_bucket",
    ),
    (
        "GeoMetroTarget",
        "core/targeting.json#/properties/geo_metros/items",
    ),
    (
        "GeoProximityTarget",
        "core/targeting.json#/properties/geo_proximity/items",
    ),
    (
        "GeoProximityTravelTime",
        "core/targeting.json#/properties/geo_proximity/items/properties/travel_time",
    ),
    (
        "GeoProximityRadius",
        "core/targeting.json#/properties/geo_proximity/items/properties/radius",
    ),
    (
        "GeoProximityGeometry",
        "core/targeting.json#/properties/geo_proximity/items/properties/geometry",
    ),
    (
        "AgeRestriction",
        "core/targeting.json#/properties/age_restriction",
    ),
    (
        "KeywordTarget",
        "core/targeting.json#/properties/keyword_targets/items",
    ),
    (
        "NegativeKeywordTarget",
        "core/targeting.json#/properties/negative_keywords/items",
    ),
    (
        "BusinessAddress",
        "core/business-entity.json#/properties/address",
    ),
    (
        "BusinessContact",
        "core/business-entity.json#/properties/contacts/items",
    ),
    (
        "BankAccount",
        "core/business-entity.json#/properties/bank",
    ),
    (
        "LegacyWebhookAuthentication",
        "core/push-notification-config.json#/properties/authentication",
    ),
    (
        "PackageCancellation",
        "core/package.json#/properties/cancellation",
    ),
    (
        "CreativeFormatAccessibility",
        "core/format.json#/properties/accessibility",
    ),
    (
        "SignalRange",
        "core/signal-definition.json#/properties/range",
    ),
    (
        "DeliveryQuartileData",
        "core/delivery-metrics.json#/properties/quartile_data",
    ),
    (
        "MediaBuyBudget",
        "media-buy/create-media-buy-request.json#/properties/total_budget",
    ),
    (
        "IOAcceptance",
        "media-buy/create-media-buy-request.json#/properties/io_acceptance",
    ),
    (
        "ArtifactWebhookConfig",
        "media-buy/create-media-buy-request.json#/properties/artifact_webhook",
    ),
    (
        "SyncGovernanceAccountResult",
        "account/sync-governance-response.json#/oneOf/0/properties/accounts/items",
    ),
    (
        "SyncGovernanceAgentResult",
        "account/sync-governance-response.json#/oneOf/0/properties/accounts/items"
        "/properties/governance_agents/items",
    ),
    (
        "DeliveryAttributionWindow",
        "media-buy/get-media-buy-delivery-request.json#/properties/attribution_window",
    ),
    (
        "DeliveryReportingDimensions",
        "media-buy/get-media-buy-delivery-request.json#/properties/reporting_dimensions",
    ),
    (
        "DeliveryReportingGeoDimension",
        "media-buy/get-media-buy-delivery-request.json#/properties/reporting_dimensions/properties/geo",
    ),
    (
        "DeliveryReportingDimension",
        "media-buy/get-media-buy-delivery-request.json#/properties/reporting_dimensions/properties/device_type",
    ),
    (
        "GovernanceDeliveryMetrics",
        "governance/check-governance-request.json#/properties/delivery_metrics",
    ),
    (
        "GovernanceDeliveryReportingPeriod",
        "governance/check-governance-request.json#/properties/delivery_metrics"
        "/properties/reporting_period",
    ),
    (
        "GovernanceAudienceDistribution",
        "governance/check-governance-request.json#/properties/delivery_metrics"
        "/properties/audience_distribution",
    ),
    (
        "ReportPlanOutcomeDelivery",
        "governance/report-plan-outcome-request.json#/properties/delivery",
    ),
    (
        "ReportPlanOutcomeSellerResponse",
        "governance/report-plan-outcome-request.json#/properties/seller_response",
    ),
    (
        "ReportPlanOutcomeSellerPackage",
        "governance/report-plan-outcome-request.json#/properties/seller_response"
        "/properties/packages/items",
    ),
    (
        "ReportPlanOutcomeDeliveryReportingPeriod",
        "governance/report-plan-outcome-request.json#/properties/delivery"
        "/properties/reporting_period",
    ),
    (
        "ReportPlanOutcomeError",
        "governance/reported-outcome-error.json",
    ),
    (
        "ReportPlanOutcomePlanSummary",
        "governance/report-plan-outcome-response.json#/properties/plan_summary",
    ),
    (
        "PolicyExemplars",
        "governance/policy-entry.json#/properties/exemplars",
    ),
    (
        "PolicyExemplar",
        "governance/policy-entry.json#/$defs/exemplar",
    ),
    (
        "GetProductsIncompleteItem",
        "media-buy/get-products-response.json#/properties/incomplete/items",
    ),
    (
        "ListProductsIncompleteItem",
        "media-buy/list-products-response.json#/properties/incomplete/items",
    ),
    (
        "SyncPlansPlan",
        "governance/sync-plans-response.json#/properties/plans/items",
    ),
    (
        "SyncPlansPlanCategory",
        "governance/sync-plans-response.json#/properties/plans/items/properties/categories/items",
    ),
    (
        "SyncPlansResolvedPolicy",
        "governance/sync-plans-response.json#/properties/plans/items/properties/resolved_policies/items",
    ),
    (
        "CheckGovernanceFinding",
        "governance/check-governance-response.json#/properties/findings/items",
    ),
    (
        "ReportPlanOutcomeFinding",
        "governance/report-plan-outcome-response.json#/properties/findings/items",
    ),
    (
        "PlanAuditLog",
        "governance/get-plan-audit-logs-response.json#/properties/plans/items",
    ),
    (
        "PlanAuditBudget",
        "governance/get-plan-audit-logs-response.json#/properties/plans/items"
        "/properties/budget",
    ),
    (
        "PlanAuditChannelAllocation",
        "governance/get-plan-audit-logs-response.json#/properties/plans/items"
        "/properties/channel_allocation/additionalProperties",
    ),
    (
        "PlanAuditSummary",
        "governance/get-plan-audit-logs-response.json#/properties/plans/items"
        "/properties/summary",
    ),
    (
        "PlanAuditStatusCounts",
        "governance/get-plan-audit-logs-response.json#/properties/plans/items"
        "/properties/summary/properties/statuses",
    ),
    (
        "PlanAuditEscalation",
        "governance/get-plan-audit-logs-response.json#/properties/plans/items"
        "/properties/summary/properties/escalations/items",
    ),
    (
        "PlanAuditDriftMetrics",
        "governance/get-plan-audit-logs-response.json#/properties/plans/items"
        "/properties/summary/properties/drift_metrics",
    ),
    (
        "PlanAuditDriftThresholds",
        "governance/get-plan-audit-logs-response.json#/properties/plans/items"
        "/properties/summary/properties/drift_metrics/properties/thresholds",
    ),
    (
        "PlanAuditEntry",
        "governance/get-plan-audit-logs-response.json#/properties/plans/items"
        "/properties/entries/items",
    ),
    (
        "PlanAuditFinding",
        "governance/get-plan-audit-logs-response.json#/properties/plans/items"
        "/properties/entries/items/properties/findings/items",
    ),
    (
        "PlanAuditGovernedAction",
        "governance/get-plan-audit-logs-response.json#/properties/plans/items"
        "/properties/governed_actions/items",
    ),
    (
        "CreativeAgentRef",
        "media-buy/list-creative-formats-response.json#/properties/creative_agents/items",
    ),
    (
        "BuildCreativePreviewInput",
        "media-buy/build-creative-request.json#/properties/preview_inputs/items",
    ),
    (
        "BuildCreativeMaxSpend",
        "media-buy/build-creative-request.json#/properties/max_spend",
    ),
    (
        "BuildCreativeVariantAxis",
        "media-buy/build-creative-request.json#/properties/variant_axis",
    ),
    (
        "BuildCreativeSignalCondition",
        "media-buy/build-creative-request.json#/properties/signal_conditions/items",
    ),
    (
        "CollectionRequestPagination",
        "collection/get-collection-list-request.json#/properties/pagination",
    ),
    (
        "CollectionChangeSummary",
        "collection/collection-list-changed-webhook.json#/properties/change_summary",
    ),
    (
        "PropertyChangeSummary",
        "property/property-list-changed-webhook.json#/properties/change_summary",
    ),
    (
        "RightsAgentRef",
        "core/rights-constraint.json#/properties/rights_agent",
    ),
    (
        "ProductCard",
        "core/product.json#/properties/product_card",
    ),
    (
        "ProductCardDetailed",
        "core/product.json#/properties/product_card_detailed",
    ),
    (
        "CreativeFormatCard",
        "core/format.json#/properties/format_card",
    ),
    (
        "CreativeFormatCardDetailed",
        "core/format.json#/properties/format_card_detailed",
    ),
    (
        "ProvenanceAITool",
        "core/provenance.json#/properties/ai_tool",
    ),
    (
        "ProvenanceDeclaredBy",
        "core/provenance.json#/properties/declared_by",
    ),
    (
        "ProvenanceC2PA",
        "core/provenance.json#/properties/c2pa",
    ),
    (
        "ProvenanceDisclosure",
        "core/provenance.json#/properties/disclosure",
    ),
    (
        "ProvenanceDisclosureJurisdiction",
        "core/provenance.json#/properties/disclosure/properties/jurisdictions/items",
    ),
    (
        "ProvenanceDisclosureRenderGuidance",
        "core/provenance.json#/properties/disclosure/properties/jurisdictions/items"
        "/properties/render_guidance",
    ),
    (
        "ProvenanceVerification",
        "core/provenance.json#/properties/verification/items",
    ),
    (
        "ProposalBudgetGuidance",
        "core/proposal.json#/properties/total_budget_guidance",
    ),
    (
        "InsertionOrderTerms",
        "core/insertion-order.json#/properties/terms",
    ),
    (
        "InsertionOrderBudget",
        "core/insertion-order.json#/properties/terms/properties/total_budget",
    ),
    (
        "InstallmentDerivative",
        "core/installment.json#/properties/derivative_of",
    ),
    (
        "ProductMetricOptimization",
        "core/product.json#/properties/metric_optimization",
    ),
    (
        "ProductConversionTracking",
        "core/product.json#/properties/conversion_tracking",
    ),
    (
        "ProductTrustedMatch",
        "core/product.json#/properties/trusted_match",
    ),
    (
        "ProductTrustedMatchProvider",
        "core/product.json#/properties/trusted_match/properties/providers/items",
    ),
    (
        "ProductMaterialSubmission",
        "core/product.json#/properties/material_submission",
    ),
    (
        "ProductFilterBudgetRange",
        "core/product-filters.json#/properties/budget_range",
    ),
    (
        "ProductFilterMetro",
        "core/product-filters.json#/properties/metros/items",
    ),
    (
        "ProductFilterTrustedMatch",
        "core/product-filters.json#/properties/trusted_match",
    ),
    (
        "ProductFilterTrustedMatchProvider",
        "core/product-filters.json#/properties/trusted_match/properties/providers/items",
    ),
    (
        "ProductFilterGeoTargetingRequirement",
        "core/product-filters.json#/properties/required_geo_targeting/items",
    ),
    (
        "ProductFilterGeoProximity",
        "core/product-filters.json#/properties/geo_proximity/items",
    ),
    (
        "ProductFilterTravelTime",
        "core/product-filters.json#/properties/geo_proximity/items/properties/travel_time",
    ),
    (
        "ProductFilterRadius",
        "core/product-filters.json#/properties/geo_proximity/items/properties/radius",
    ),
    (
        "ProductFilterGeometry",
        "core/product-filters.json#/properties/geo_proximity/items/properties/geometry",
    ),
    (
        "ProductFilterKeyword",
        "core/product-filters.json#/properties/keywords/items",
    ),
    (
        "ProductOfferFilterAvailabilityHorizon",
        "core/product-offer-filters.json#/properties/availability_horizon",
    ),
    (
        "ProductOfferFilterMetro",
        "core/product-offer-filters.json#/properties/metros/items",
    ),
    (
        "ProductOfferFilterTrustedMatch",
        "core/product-offer-filters.json#/properties/trusted_match",
    ),
    (
        "ProductOfferFilterTrustedMatchProvider",
        "core/product-offer-filters.json#/properties/trusted_match/properties/providers/items",
    ),
    (
        "ProductOfferFilterPerformanceStandard",
        "core/product-offer-filters.json#/properties/required_performance_standards/items",
    ),
    (
        "ProductOfferFilterVendorMetric",
        "core/product-offer-filters.json#/properties/required_vendor_metrics/items",
    ),
    (
        "PriceAdjustment",
        "pricing-options/price-breakdown.json#/properties/adjustments/items",
    ),
    (
        "CreativeFormatDisclosureCapability",
        "core/format.json#/properties/disclosure_capabilities/items",
    ),
    (
        "CreativeAssetInput",
        "core/creative-asset.json#/properties/inputs/items",
    ),
    (
        "TargetingStoreCatchment",
        "core/targeting.json#/properties/store_catchments/items",
    ),
    (
        "DeliveryEventTypeMetrics",
        "core/delivery-metrics.json#/properties/by_event_type/items",
    ),
    (
        "DeliveryDOOHMetrics",
        "core/delivery-metrics.json#/properties/dooh_metrics",
    ),
    (
        "DeliveryDOOHVenueBreakdown",
        "core/delivery-metrics.json#/properties/dooh_metrics/properties/venue_breakdown/items",
    ),
    (
        "DeliveryViewability",
        "core/delivery-metrics.json#/properties/viewability",
    ),
    (
        "DeliveryActionSourceMetrics",
        "core/delivery-metrics.json#/properties/by_action_source/items",
    ),
    (
        "MediaBuyDailyBreakdown",
        "media-buy/get-media-buy-delivery-response.json"
        "#/properties/media_buy_deliveries/items/properties/daily_breakdown/items",
    ),
    (
        "PackageCatalogItemDelivery",
        "core/catalog-item-delivery-metrics.json",
    ),
    (
        "PackageCreativeDelivery",
        "core/creative-delivery-metrics.json",
    ),
    (
        "PackageKeywordDelivery",
        "core/keyword-delivery-metrics.json",
    ),
    (
        "PackageGeoDelivery",
        "core/geo-delivery-metrics.json",
    ),
    (
        "PackageDeviceTypeDelivery",
        "media-buy/get-media-buy-delivery-response.json"
        "#/properties/media_buy_deliveries/items/properties/by_package/items"
        "/allOf/1/properties/by_device_type/items",
    ),
    (
        "PackageDevicePlatformDelivery",
        "media-buy/get-media-buy-delivery-response.json"
        "#/properties/media_buy_deliveries/items/properties/by_package/items"
        "/allOf/1/properties/by_device_platform/items",
    ),
    (
        "PackageAudienceDelivery",
        "media-buy/get-media-buy-delivery-response.json"
        "#/properties/media_buy_deliveries/items/properties/by_package/items"
        "/allOf/1/properties/by_audience/items",
    ),
    (
        "PackagePlacementDelivery",
        "core/placement-delivery-metrics.json",
    ),
    (
        "PackageDailyBreakdown",
        "media-buy/get-media-buy-delivery-response.json"
        "#/properties/media_buy_deliveries/items/properties/by_package/items"
        "/allOf/1/properties/daily_breakdown/items",
    ),
    (
        "OptimizationGoalTargetFrequency",
        "core/optimization-goal.json#/oneOf/0/properties/target_frequency",
    ),
    (
        "OptimizationGoalEventSource",
        "core/optimization-goal.json#/oneOf/1/properties/event_sources/items",
    ),
    (
        "ListCreativesSort",
        "creative/list-creatives-request.json#/properties/sort",
    ),
    (
        "PreviewCreativeInput",
        "creative/preview-creative-request.json#/properties/inputs/items",
    ),
    (
        "PreviewCreativeBatchRequest",
        "creative/preview-creative-request.json#/properties/requests/items",
    ),
    (
        "DeclineProposalResult",
        "media-buy/decline-proposals-response.json#/properties/results/items",
    ),
    (
        "PurchaseBinding",
        "media-buy/media-buy-commitment-response.json"
        "#/oneOf/0/properties/purchase_bindings/items",
    ),
    (
        "ReportUsageRecord",
        "account/report-usage-request.json#/properties/usage/items",
    ),
    (
        "ValidateInputTarget",
        "creative/validate-input-request.json#/properties/targets/items",
    ),
    (
        "ValidateInputResultTarget",
        "creative/validate-input-result.json#/properties/target",
    ),
    (
        "ValidateInputViolation",
        "creative/validate-input-result.json#/properties/violations/items",
    ),
    (
        "ForcedDirective",
        "compliance/comply-test-controller-response.json#/oneOf/3/properties/forced",
    ),
    (
        "ArtifactWebhookPagination",
        "content-standards/artifact-webhook-payload.json#/properties/pagination",
    ),
    (
        "PlannedDeliveryGeo",
        "core/planned-delivery.json#/properties/geo",
    ),
    (
        "CreativeBriefMessaging",
        "core/creative-brief.json#/properties/messaging",
    ),
    (
        "CreativeBriefCompliance",
        "core/creative-brief.json#/properties/compliance",
    ),
    (
        "CreativeBriefDisclosure",
        "core/creative-brief.json#/properties/compliance"
        "/properties/required_disclosures/items",
    ),
    (
        "EventContentItem",
        "core/event-custom-data.json#/properties/contents/items",
    ),
    (
        "PolicyRegulatoryFramework",
        "governance/policy-category-definition.json"
        "#/properties/regulatory_frameworks/items",
    ),
    (
        "UserMatchUID",
        "core/user-match.json#/properties/uids/items",
    ),
    # AdCP 3.3 inline shapes.
    (
        "OpportunityLaterProposals",
        "core/opportunity-context.json#/properties/later_proposals",
    ),
    (
        "CanonicalProposalHold",
        "core/canonical-proposal.json#/properties/holds/items",
    ),
    (
        "RefinementUnsatisfiedInstallmentChange",
        "media-buy/refine-proposals-response.json#/properties/results/items/properties/unsatisfied_installment_changes/items",
    ),
    (
        "DoohVenueCount",
        "core/dooh-inventory-summary.json#/definitions/DoohVenueCount",
    ),
    (
        "CanonicalInstallmentDerivation",
        "core/canonical-installment.json#/properties/derivative_of",
    ),
    (
        "CanonicalCollectionRef",
        "core/canonical-installment-ref.json#/properties/collection_ref",
    ),
    (
        "BusinessCalendarWorkingPeriod",
        "core/business-calendar.json#/properties/working_periods/items",
    ),
    (
        "AccountRequestRequested",
        "core/account-request-record.json#/properties/requested",
    ),
    (
        "CollectionRelatedCollection",
        "core/collection.json#/properties/related_collections/items",
    ),
    (
        "DeliveryPrintMetrics",
        "core/delivery-metrics.json#/properties/print_metrics",
    ),
    (
        "DeliveryDOOHBasisMetric",
        "core/delivery-metrics.json#/properties/dooh_metrics/properties/basis_metric",
    ),
    (
        "ListProductsExecutionReadiness",
        "media-buy/list-products-response.json#/properties/execution_readiness",
    ),
    (
        "DestinationDeliveryMethod",
        "core/destination.json#/oneOf/1/properties/delivery_method",
    ),
    (
        "CollectionDistributionIdentifier",
        "core/collection-distribution.json#/properties/identifiers/items",
    ),
    (
        "DeadlinePolicyMaterialStage",
        "core/deadline-policy.json#/properties/material_stages/items",
    ),
    (
        "PublishedPostIdentityRef",
        "core/assets/published-post-asset.json#/properties/identity_ref",
    ),
    (
        "PublishedPostReferenceAuthorization",
        "core/assets/published-post-asset.json#/properties/reference_authorization",
    ),
])

INLINE_SCHEMA_DESCRIPTIONS = {
    'GetSignalsResponseSignal': (
        'GetSignals response row with listing identity, enrichment, activation, and pricing fields.'
    ),
    'SignalCoverageForecastScope': 'Explicit denominator for the coverage forecast.',
    'CommittedMediaBuy': 'Committed Media Buy, the commitment result with status "completed".',
    'CommitmentError': 'Commitment Error, the commitment result with status "failed".',
    'CommitmentSubmitted': 'Commitment Submitted, the commitment result with status "submitted".',
}

FIELD_DESCRIPTION_OVERRIDES = {
    ('GetAdcpCapabilitiesResponse', 'supported_protocols'): 'AdCP protocols this agent supports.',
}

ENUM_DESCRIPTION_OVERRIDES = {
    'ProposalStatus': 'Lifecycle status of a proposal.',
}

FIELD_DESCRIPTION_FALLBACK_SPECS = {
    ('GetSignalsResponseSignal', name): f'core/signal-definition.json#/properties/{name}'
    for name in (
        'segmentation_criteria',
        'criteria_url',
        'data_sources',
        'methodology',
        'audience_expansion',
        'device_expansion',
        'refresh_cadence',
        'lookback_window',
        'onboarder',
        'countries',
        'consent_basis',
        'art9_basis',
        'modeling',
        'dts_compliant_version',
    )
}

# Inline object helpers generated as plain structs drop unknown properties on
# unmarshal/remarshal. Closed registrations are only safe while the schema keeps
# `additionalProperties: false`; open registrations are explicit so a new inline
# helper cannot silently default to data-dropping open-object semantics.
CLOSED_INLINE_SCHEMA_TYPES = frozenset({
    'MetricQualifier',
    'ForecastPointDimension',
    'CanonicalCollectionRef',
})

OPEN_INLINE_SCHEMA_TYPES = frozenset({
    'RefinementCapability',
    'ReportPlanOutcomeError',
    'ReachWindow',
    'ForecastViewability',
    'CreativeProvenanceRequirements',
    'ProvenanceEmbeddedProvenance',
    'ProvenanceWatermark',
    'DeliveryWindow',
    'DeliveryWindowPackage',
    'ProductCardSpecification',
    'ProductOfferFilterTrustedMatchProvider',
    'ProductOfferFilterPerformanceStandard',
    'GetProductsFilterDiagnostics',
    'CapabilitiesWholesaleFeedVersioning',
    'CapabilitiesWholesaleFeedWebhooks',
    'GetSignalsResponseSignal',
    'SignalCoverageForecastScope',
    'DeliveryAggregatedTotals',
    'MediaBuyDeliveryTotals',
    'MediaBuyDelivery',
    'PackageDelivery',
    'ProductDeliveryMeasurement',
    'ProductCatalogMatch',
    'SyncGovernanceAccountResult',
    'AccountCreditLimit',
    'GeoProximityTarget',
    'CreativeFormatAccessibility',
    'DeliveryQuartileData',
    'IOAcceptance',
    'ArtifactWebhookConfig',
    'PreviewCreativeInput',
    'PreviewCreativeBatchRequest',
    'ValidateInputTarget',
    'ValidateInputResultTarget',
    'ValidateInputViolation',
    'DeliveryAttributionWindow',
    'DeliveryReportingDimensions',
    'DeliveryReportingGeoDimension',
    'DeliveryReportingDimension',
    'ReportPlanOutcomeSellerResponse',
    'ReportPlanOutcomeSellerPackage',
    'CreativeAgentRef',
    'BuildCreativePreviewInput',
    'BuildCreativeMaxSpend',
    'BuildCreativeVariantAxis',
    'BuildCreativeSignalCondition',
    'RightsAgentRef',
    'ProductCard',
    'ProductCardDetailed',
    'CreativeFormatCard',
    'CreativeFormatCardDetailed',
    'ProvenanceAITool',
    'ProvenanceDeclaredBy',
    'ProvenanceC2PA',
    'ProvenanceDisclosure',
    'ProvenanceDisclosureJurisdiction',
    'ProvenanceDisclosureRenderGuidance',
    'ProvenanceVerification',
    'ProposalBudgetGuidance',
    'InsertionOrderTerms',
    'InsertionOrderBudget',
    'ProductMetricOptimization',
    'ProductConversionTracking',
    'ProductTrustedMatch',
    'ProductTrustedMatchProvider',
    'ProductMaterialSubmission',
    'ProductFilterBudgetRange',
    'ProductFilterTrustedMatchProvider',
    'ProductFilterGeoProximity',
    'PriceAdjustment',
    'CreativeFormatDisclosureCapability',
    'CreativeAssetInput',
    'TargetingStoreCatchment',
    'DeliveryEventTypeMetrics',
    'DeliveryDOOHMetrics',
    'DeliveryDOOHVenueBreakdown',
    'DeliveryViewability',
    'DeliveryActionSourceMetrics',
    'MediaBuyDailyBreakdown',
    'PackageCatalogItemDelivery',
    'PackageCreativeDelivery',
    'PackageKeywordDelivery',
    'PackageGeoDelivery',
    'PackageDeviceTypeDelivery',
    'PackageDevicePlatformDelivery',
    'PackageAudienceDelivery',
    'PackagePlacementDelivery',
    'PackageDailyBreakdown',
    'OptimizationGoalTargetFrequency',
    'OptimizationGoalEventSource',
    'ListCreativesSort',
    'ArtifactWebhookPagination',
    'ArtifactWebhookArtifact',
    'ArtifactMetadata',
    'ArtifactIdentifiers',
    'PlannedDeliveryGeo',
    'CreativeBriefMessaging',
    'CreativeBriefCompliance',
    'CreativeBriefDisclosure',
    'EventContentItem',
    'UserMatchUID',
    'ReportUsageRecord',
    # Open since AdCP 3.3 (additionalProperties: true), or new in it.
    'AccountRequestRequested',
    'BusinessCalendarWorkingPeriod',
    'CanonicalInstallmentDerivation',
    'CollectionDistributionIdentifier',
    'CollectionRelatedCollection',
    'DeadlinePolicyMaterialStage',
    'DeliveryDOOHBasisMetric',
    'DeliveryPrintMetrics',
    'DestinationDeliveryMethod',
    'DoohVenueCount',
    'ListProductsExecutionReadiness',
    'CanonicalProposalHold',
    'OpportunityLaterProposals',
    'PublishedPostIdentityRef',
    'RefinementUnsatisfiedInstallmentChange',
    'PublishedPostReferenceAuthorization',
    'AccountGovernanceAgent',
    'AgeRestriction',
    'AlternativesRequest',
    'AuditObservationClaimedValue',
    'AuditObservationDetails',
    'BankAccount',
    'BusinessAddress',
    'BusinessContact',
    'CPMConstraint',
    'CheckGovernanceFinding',
    'CollectionChangeSummary',
    'CollectionRequestPagination',
    'CreativeAcceptedVerifier',
    'DeclineProposalResult',
    'FilterExclusionDiagnostic',
    'FlightConstraint',
    'ForcedDirective',
    'GeoMetroTarget',
    'GeoProximityGeometry',
    'GeoProximityRadius',
    'GeoProximityTravelTime',
    'GetProductsIncompleteItem',
    'GetProductsRefineItem',
    'GetProductsRefinementAppliedItem',
    'GetSignalsIncompleteItem',
    'GovernanceAudienceDistribution',
    'GovernanceDeliveryMetrics',
    'GovernanceDeliveryReportingPeriod',
    'IdentifierMatchProof',
    'ImpressionsConstraint',
    'InstallmentDerivative',
    'KeywordTarget',
    'KeywordTargetRef',
    'KeywordTargetUpdate',
    'LegacyWebhookAuthentication',
    'ListProductsIncompleteItem',
    'MediaBuyBudget',
    'NegativeKeywordTarget',
    'PackageCancellation',
    'PlanAuditBudget',
    'PlanAuditChannelAllocation',
    'PlanAuditDriftMetrics',
    'PlanAuditDriftThresholds',
    'PlanAuditEntry',
    'PlanAuditEscalation',
    'PlanAuditFinding',
    'PlanAuditGovernedAction',
    'PlanAuditLog',
    'PlanAuditStatusCounts',
    'PlanAuditSummary',
    'PolicyExemplar',
    'PolicyExemplars',
    'PolicyRegulatoryFramework',
    'ProductFilterGeoTargetingRequirement',
    'ProductFilterGeometry',
    'ProductFilterKeyword',
    'ProductFilterMetro',
    'ProductFilterRadius',
    'ProductFilterTravelTime',
    'ProductFilterTrustedMatch',
    'ProductOfferFilterAvailabilityHorizon',
    'ProductOfferFilterMetro',
    'ProductOfferFilterTrustedMatch',
    'ProductOfferFilterVendorMetric',
    'PropertyChangeSummary',
    'ProvenanceVerifyAgent',
    'PurchaseBinding',
    'RefinementConstraints',
    'RefinementResult',
    'ReportPlanOutcomeDelivery',
    'ReportPlanOutcomeDeliveryReportingPeriod',
    'ReportPlanOutcomeFinding',
    'ReportPlanOutcomePlanSummary',
    'ReportingBucket',
    'ReportingVendorMetric',
    'RequestedCommittedMetric',
    'RequiredVendorMetric',
    'SignalDataSubjectRights',
    'SignalDataSubjectRightsChannel',
    'SignalModeling',
    'SignalModelingDisclosure',
    'SignalModelingDisclosureJurisdiction',
    'SignalModelingSeedSource',
    'SignalOnboarder',
    'SignalRange',
    'SignalTaxonomy',
    'SignalTaxonomyValue',
    'SignalTaxonomyValueMapping',
    'SyncGovernanceAgentResult',
    'SyncPlansPlan',
    'SyncPlansPlanCategory',
    'SyncPlansResolvedPolicy',
    'UpstreamRecordedCall',
})

# Shared inline helper types are generated from one schema pointer but reused by
# INLINE_TYPE_HINTS for sibling schema pointers. lint.py verifies these siblings
# keep the same property set before we keep reusing a single Go type.
SHARED_INLINE_OVERRIDES = {
    "GetProductsIncompleteItem": [
        "media-buy/get-products-response.json#/properties/incomplete/items",
        "media-buy/request-proposals-response.json#/properties/incomplete/items",
    ],
    "MetricQualifier": [
        "core/delivery-metric-aggregate.json#/oneOf/0/properties/qualifier",
        "core/missing-metric.json#/oneOf/0/properties/qualifier",
    ],
    "DeliveryReportingDimension": [
        "media-buy/get-media-buy-delivery-request.json"
        "#/properties/reporting_dimensions/properties/device_type",
        "media-buy/get-media-buy-delivery-request.json"
        "#/properties/reporting_dimensions/properties/device_platform",
        "media-buy/get-media-buy-delivery-request.json"
        "#/properties/reporting_dimensions/properties/audience",
        "media-buy/get-media-buy-delivery-request.json"
        "#/properties/reporting_dimensions/properties/placement",
    ],
    "PreviewCreativeInput": [
        "creative/preview-creative-request.json#/properties/inputs/items",
        "creative/preview-creative-request.json"
        "#/properties/requests/items/properties/inputs/items",
    ],
}

# Inline hints that deliberately reuse an existing generated type for a sibling
# inline schema. lint.py verifies the source inline schema and target type keep
# the same field and requiredness shape.
CROSS_TYPE_INLINE_HINTS = {
    ('PerformanceFeedback', 'measurement_period'): 'DatetimeRange',
    ('RequestProposalsResponse', 'incomplete'): 'GetProductsIncompleteItem',
    ('AcceptProposalRequest', 'total_budget'): 'MediaBuyBudget',
    ('BuyProductsRequest', 'total_budget'): 'MediaBuyBudget',
    ('AcceptProposalRequest', 'io_acceptance'): 'IOAcceptance',
    ('ControlMediaBuyRequest', 'total_budget'): 'MediaBuyBudget',
}

# Named enum helpers generated from inline JSON Schema pointers. These cover
# important SDK validation values that are not standalone enum schema files.
INLINE_ENUM_TYPES = OrderedDict([
    (
        "OptimizationMetric",
        {
            "schema": "core/optimization-goal.json",
            "one_of_kind": "metric",
            "property": "metric",
        },
    ),
    # media-buy/product-fields.json is an array of this enum; the request's
    # `fields` is []ProductField (INLINE_TYPE_HINTS).
    (
        "ProductField",
        {"schema": "media-buy/product-fields.json#/items"},
    ),
])

# Named helper types generated for simple union schemas. These cover the common
# protocol shape "single scalar or array of the same scalar" without falling
# back to `any`.
UNION_SCHEMA_TYPES = OrderedDict([
    (
        "MediaBuyStatusFilter",
        (
            "media-buy/get-media-buys-request.json#/properties/status_filter",
            "media-buy/get-media-buy-delivery-request.json#/properties/status_filter",
        ),
    ),
])

# Hand-written types that should be drift-checked against a schema path or JSON
# pointer. lint.py imports this table; keep it here so generator/lint ownership
# lives in one place.
HAND_WRITTEN_SCHEMA_SPECS = {
    'Product': 'core/product.json',
    'Package': 'core/package.json',
    'CreativeAssignment': 'core/creative-assignment.json',
    'Targeting': 'core/targeting.json',
    'FormatRef': 'core/format-id.json',
    'PricingOption': 'core/pricing-option.json',
    'Signal': 'core/signal-definition.json',
    'SignalPricing': 'core/signal-pricing.json',
    'Deployment': 'core/deployment.json',
    'CreativeFormat': 'core/format.json',
    'VendorPricingOption': 'core/vendor-pricing-option.json',
    'MeasurementTerms': 'core/measurement-terms.json',
    'MeasurementWindow': 'core/measurement-window.json',
    'PerformanceStandard': 'core/performance-standard.json',
    'Duration': 'core/duration.json',
    'CancellationPolicy': 'core/cancellation-policy.json',
    'CollectionListRef': 'core/collection-list-ref.json',
    'CreativeConsumption': 'core/creative-consumption.json',
    'IndustryIdentifier': 'core/industry-identifier.json',
    'ContentRating': 'core/content-rating.json',
    'AttributionWindow': 'core/attribution-window.json',
    'CapabilitiesData': 'protocol/get-adcp-capabilities-response.json',
    'ADCPVersion': 'protocol/get-adcp-capabilities-response.json#/properties/adcp',
    'IdempotencyCaps': 'protocol/get-adcp-capabilities-response.json#/properties/adcp/properties/idempotency',
    'AccountCapabilities': 'protocol/get-adcp-capabilities-response.json#/properties/account',
    'MediaBuyCapabilities': 'protocol/get-adcp-capabilities-response.json#/properties/media_buy',
    'MediaBuyExecution': 'protocol/get-adcp-capabilities-response.json#/properties/media_buy/properties/execution',
    'TrustedMatchCaps': 'protocol/get-adcp-capabilities-response.json#/properties/media_buy/properties/execution/properties/trusted_match',
    'CreativeSpecsCaps': 'protocol/get-adcp-capabilities-response.json#/properties/media_buy/properties/execution/properties/creative_specs',
    'TargetingCaps': 'protocol/get-adcp-capabilities-response.json#/properties/media_buy/properties/execution/properties/targeting',
    'GeoMetrosCaps': 'protocol/get-adcp-capabilities-response.json#/properties/media_buy/properties/execution/properties/targeting/properties/geo_metros',
    'GeoPostalAreasCaps': 'protocol/get-adcp-capabilities-response.json#/properties/media_buy/properties/execution/properties/targeting/properties/geo_postal_areas',
    'GeoProximityCaps': 'protocol/get-adcp-capabilities-response.json#/properties/media_buy/properties/execution/properties/targeting/properties/geo_proximity',
    'AgeRestrictionCaps': 'protocol/get-adcp-capabilities-response.json#/properties/media_buy/properties/execution/properties/targeting/properties/age_restriction',
    'KeywordMatchCaps': 'protocol/get-adcp-capabilities-response.json#/properties/media_buy/properties/execution/properties/targeting/properties/keyword_targets',
    'AudienceTargetingCaps': 'protocol/get-adcp-capabilities-response.json#/properties/media_buy/properties/audience_targeting',
    'MatchingLatencyRange': 'protocol/get-adcp-capabilities-response.json#/properties/media_buy/properties/audience_targeting/properties/matching_latency_hours',
    'ConversionTrackingCaps': 'protocol/get-adcp-capabilities-response.json#/properties/media_buy/properties/conversion_tracking',
    'AttributionWindowOption': 'protocol/get-adcp-capabilities-response.json#/properties/media_buy/properties/conversion_tracking/properties/attribution_windows/items',
    'ContentStandardsCaps': 'protocol/get-adcp-capabilities-response.json#/properties/media_buy/properties/content_standards',
    'PortfolioCaps': 'protocol/get-adcp-capabilities-response.json#/properties/media_buy/properties/portfolio',
    'SignalsCapabilities': 'protocol/get-adcp-capabilities-response.json#/properties/signals',
    'GovernanceCapabilities': 'protocol/get-adcp-capabilities-response.json#/properties/governance',
    'GovernanceFeature': 'protocol/get-adcp-capabilities-response.json#/properties/governance/properties/property_features/items',
    'FeatureRange': 'protocol/get-adcp-capabilities-response.json#/properties/governance/properties/property_features/items/properties/range',
    'SICapabilities': 'protocol/get-adcp-capabilities-response.json#/properties/sponsored_intelligence',
    'SIEndpoint': 'protocol/get-adcp-capabilities-response.json#/properties/sponsored_intelligence/properties/endpoint',
    'SITransport': 'protocol/get-adcp-capabilities-response.json#/properties/sponsored_intelligence/properties/endpoint/properties/transports/items',
    'BrandCapabilities': 'protocol/get-adcp-capabilities-response.json#/properties/brand',
    'CreativeCapabilities': 'protocol/get-adcp-capabilities-response.json#/properties/creative',
    'RequestSigningCapabilities': 'protocol/get-adcp-capabilities-response.json#/properties/request_signing',
    'WebhookSigningCapabilities': 'protocol/get-adcp-capabilities-response.json#/properties/webhook_signing',
    'IdentityCapabilities': 'protocol/get-adcp-capabilities-response.json#/properties/identity',
    'IdentityKeyOrigins': 'protocol/get-adcp-capabilities-response.json#/properties/identity/properties/key_origins',
    'IdentityCompromiseNotification': 'protocol/get-adcp-capabilities-response.json#/properties/identity/properties/compromise_notification',
    'ComplianceTestingCapabilities': 'protocol/get-adcp-capabilities-response.json#/properties/compliance_testing',
    'OptimizationGoalCostPerTarget': 'core/optimization-goal.json#/oneOf/0/properties/target/oneOf/0',
    'OptimizationGoalThresholdRateTarget': 'core/optimization-goal.json#/oneOf/0/properties/target/oneOf/1',
    'OptimizationGoalPerAdSpendTarget': 'core/optimization-goal.json#/oneOf/1/properties/target/oneOf/1',
    'OptimizationGoalMaximizeValueTarget': 'core/optimization-goal.json#/oneOf/1/properties/target/oneOf/2',
    # Request item types: each is paired with the request schema node the
    # generated request field points at. Drift they still carry is listed
    # field by field in lint.py's KNOWN_SCHEMA_GAPS.
    'AccountInput': 'account/sync-accounts-request.json#/properties/accounts/items',
    'CatalogInput': 'media-buy/sync-catalogs-request.json#/properties/catalogs/items',
    'CreativeFilters': 'creative/list-creatives-request.json#/properties/filters',
    'CreativeInput': 'creative/sync-creatives-request.json#/properties/creatives/items',
    'GovernanceAccountInput': 'account/sync-governance-request.json#/properties/accounts/items',
    'DestinationInput': 'signals/activate-signal-request.json#/properties/destinations/items',
    'SyncCreativeAssignment': 'creative/sync-creatives-request.json#/properties/assignments/items',
    # Shapes nested in another hand-written type or a core schema, paired by
    # JSON pointer where they have no standalone schema file.
    'PlanBudgetAllocation': 'governance/sync-plans-request.json#/properties/plans/items/properties/budget/properties/allocations/additionalProperties',
    'PlanChannelMixTarget': 'governance/sync-plans-request.json#/properties/plans/items/properties/channels/properties/mix_targets/additionalProperties',
    'PlanChannels': 'governance/sync-plans-request.json#/properties/plans/items/properties/channels',
    'PlanDelegation': 'governance/sync-plans-request.json#/properties/plans/items/properties/delegations/items',
    'PlanFlight': 'governance/sync-plans-request.json#/properties/plans/items/properties/flight',
    'PlanPortfolio': 'governance/sync-plans-request.json#/properties/plans/items/properties/portfolio',
    'MediaBuyHistoryEntry': 'media-buy/get-media-buys-response.json#/properties/media_buys/items/properties/history/items',
    'PackageSnapshot': 'media-buy/get-media-buys-response.json#/properties/media_buys/items/properties/packages/items/properties/snapshot',
    'Preview': 'creative/preview-creative-response.json#/oneOf/0/properties/previews/items',
    'CollectionListFilters': 'collection/collection-list-filters.json',
    'DistributionID': 'collection/collection-list-filters.json#/properties/exclude_distribution_ids/items',
    'DataSubjectContestation': 'core/brand-ref.json#/properties/data_subject_contestation',
    'BrandKitOverride': 'core/brand-ref.json#/properties/brand_kit_override',
    'BrandKitOverrideColors': 'core/brand-ref.json#/properties/brand_kit_override/properties/colors',
    'MakegoodPolicy': 'core/measurement-terms.json#/properties/makegood_policy',
    'ReportingAdjustmentReceipt': 'core/reporting-adjustment-receipt.json',
    'ReportingConsumerStatus': 'core/reporting-consumer-status.json',
    'ReportingConsumerStatusPeriod': 'core/reporting-consumer-status.json#/properties/period',
    # Hand-written types that stood in lint's EXEMPT set. oneOf flatteners are
    # paired with their union schema (lint compares the union of the variants'
    # properties); response items and nested shapes with the node their holding
    # field maps to. The drift each still carries is listed field by field in
    # lint.py's KNOWN_SCHEMA_GAPS.
    'AccountReference': 'core/account-ref.json',
    'ActivationKey': 'core/activation-key.json',
    'BrandReference': 'core/brand-ref.json',
    'OptimizationGoal': 'core/optimization-goal.json',
    'PublisherPropertySelector': 'core/publisher-property-selector.json',
    'SignalID': 'core/signal-id.json',
    'AccountResult': 'account/sync-accounts-response.json#/oneOf/0/properties/accounts/items',
    'CatalogResult': 'media-buy/sync-catalogs-response.json#/oneOf/0/properties/catalogs/items',
    'CreativeResult': 'creative/sync-creatives-response.json#/oneOf/0/properties/creatives/items',
    'EventSourceInput': 'media-buy/sync-event-sources-request.json#/properties/event_sources/items',
    'EventSourceResult': 'media-buy/sync-event-sources-response.json#/oneOf/0/properties/event_sources/items',
    'GovernanceAccount': 'account/sync-governance-response.json#/oneOf/0/properties/accounts/items/properties/account',
    # Request and response items differ (the request's carries a required
    # `authentication`, the response's is url only and closed), and the Go type
    # serves both. The request's is compared, the wider of the two:
    # GovernanceAgent.MarshalJSON omits a nil authentication, and
    # GovernanceResult.MarshalJSON reduces its agents to the url.
    'GovernanceAgent': 'account/sync-governance-request.json#/properties/accounts/items/properties/governance_agents/items',
    'GovernanceAgentAuthentication': 'account/sync-governance-request.json#/properties/accounts/items/properties/governance_agents/items/properties/authentication',
    'GovernanceResult': 'account/sync-governance-response.json#/oneOf/0/properties/accounts/items',
    'DeliveryData': 'media-buy/get-media-buy-delivery-response.json',
    'ProductsData': 'media-buy/get-products-response.json',
    'MediaBuyData': 'media-buy/get-media-buys-response.json#/properties/media_buys/items',
    'PackageCreativeApproval': 'media-buy/get-media-buys-response.json#/properties/media_buys/items/properties/packages/items/properties/creative_approvals/items',
    'PreviewRender': 'creative/preview-render.json',
    'PreviewEmbedding': 'creative/preview-render.json#/oneOf/1/properties/embedding',
    'PreviewRendererMetadata': 'core/preview-renderer-metadata.json',
    'Render': 'creative/preview-render.json#/oneOf/0/properties/dimensions',
    'ReportingPeriod': 'media-buy/get-media-buy-delivery-response.json#/properties/reporting_period',
    'ReportingReceipt': 'core/reporting-receipt.json',
    'ReportingReceiptResult': 'media-buy/sync-reporting-receipts-response.json#/properties/results/items',
    'ReportingStatusResult': 'media-buy/sync-reporting-status-response.json#/properties/results/items',
    'BaseCollectionSource': 'collection/base-collection-source.json',
    'CollectionList': 'collection/collection-list.json',
    'CollectionPagination': 'collection/get-collection-list-request.json#/properties/pagination',
    'ResolvedCollection': 'collection/get-collection-list-response.json#/properties/collections/items',
    'BillingMeasurement': 'core/measurement-terms.json#/properties/billing_measurement',
    'CancellationFee': 'core/cancellation-policy.json#/properties/cancellation_fee',
    'Plan': 'governance/sync-plans-request.json#/properties/plans/items',
    'PlanBudget': 'governance/sync-plans-request.json#/properties/plans/items/properties/budget',
    'PlanDelegationBudget': 'governance/sync-plans-request.json#/properties/plans/items/properties/delegations/items/properties/budget_limit',
    'PlanPortfolioBudgetCap': 'governance/sync-plans-request.json#/properties/plans/items/properties/portfolio/properties/total_budget_cap',
    'SignalFilters': 'core/signal-filters.json',
    'StateTransition': 'compliance/comply-test-controller-response.json#/oneOf/1',
    'SimulationResult': 'compliance/comply-test-controller-response.json#/oneOf/2',
    'ReportedSpend': 'compliance/comply-test-controller-request.json#/properties/params/properties/reported_spend',
}

# Hand-written inline types that do not have standalone schema files but should
# still be structurally drift-checked against their owning schema pointers.
HAND_WRITTEN_INLINE_SCHEMA_SPECS = {
    'AccountSetup': [
        'core/account.json#/properties/setup',
        'account/sync-accounts-response.json#/oneOf/0/properties/accounts/items/properties/setup',
        'bundled/creative/list-creatives-response.json#/properties/creatives/items/properties/account/properties/setup',
        'bundled/creative/sync-creatives-response.json#/oneOf/0/properties/creatives/items/properties/account/properties/setup',
        'bundled/media-buy/create-media-buy-response.json#/oneOf/0/properties/account/properties/setup',
        'bundled/media-buy/get-media-buys-response.json#/properties/media_buys/items/properties/account/properties/setup',
    ],
    'CheckGovernanceCondition': [
        'governance/check-governance-response.json#/properties/conditions/items',
    ],
}

# Map schema-derived Go names to the preferred Go name. Applied both when
# resolving $ref targets and when emitting core/tool schema structs, so a
# schema named brand-ref.json emits as `type BrandReference struct` and every
# reference to it uses that same alias.
# pascal_case('format-id') produces 'FormatID' today (acronym-aware). Only the
# current casing needs mapping here; if pascal_case output changes, update both.
REF_ALIASES = {
    'BrandRef': 'BrandReference',
    'AccountRef': 'AccountReference',
    'PackageRequest': 'PackageInput',
    'FormatID': 'FormatRef',
    'MediaBuy': 'MediaBuyData',
    'Format': 'CreativeFormat',
    'SignalDefinition': 'Signal',
    'SignalPricingOption': 'SignalPricing',
    'ProposalBudgetConstraint': 'BudgetConstraint',
    'RefineProposalsResponse': 'RefineProposalsData',
    'DeliveryMetrics': 'DeliveryTotals',
    'StartTiming': 'string',  # start_time is a string or "asap"
    # enums/canonical-media-buy-action.json is the string enum and already owns
    # CanonicalMediaBuyAction in Go; core/canonical-media-buy-action.json is the
    # object that available_actions items reference.
    'CanonicalMediaBuyAction': 'CanonicalAvailableAction',
    # core/audience-source.json is the reference object (a dataset or a
    # platform segment) that core/deployment.json's `delivery` points at;
    # enums/audience-source.json is the string enum that owns AudienceSource.
    'AudienceSource': 'AudienceSourceRef',
    # core/keyword-target.json (package-control.json's keyword add/remove rows)
    # PascalCases to KeywordTarget, which the inline items of
    # core/targeting.json#/properties/keyword_targets already own and export
    # (INLINE_SCHEMA_TYPES). The two schemas are not the same file.
    'KeywordTarget': 'CanonicalKeywordTarget',
    'AccountInput': 'AccountInput',
    'GovernanceAccountInput': 'GovernanceAccountInput',
    'CreativeInput': 'CreativeInput',
    'DestinationInput': 'DestinationInput',
}

# Inline array/item type hints: when a schema has an inline object or oneOf with
# no named $ref, map (struct_name, field) -> Go type. Non-array hints may include
# a leading `*` for optional inline object fields; array fields wrap the hinted
# item type as `[]{hint}`, so pointer hints on arrays produce `[]*T`.
INLINE_TYPE_HINTS = {
    ('SyncAccountsRequest', 'accounts'): 'AccountInput',
    ('SyncGovernanceRequest', 'accounts'): 'GovernanceAccountInput',
    ('SyncCreativesRequest', 'creatives'): 'CreativeInput',
    ('SyncCreativesRequest', 'assignments'): 'SyncCreativeAssignment',
    ('ListCreativesRequest', 'filters'): 'CreativeFilters',
    ('SyncCatalogsRequest', 'catalogs'): 'CatalogInput',
    ('SyncEventSourcesRequest', 'event_sources'): 'EventSourceInput',
    ('LogEventRequest', 'events'): 'map[string]any',
    ('ActivateSignalRequest', 'destinations'): 'DestinationInput',
    ('GetSignalsRequest', 'filters'): 'SignalFilters',
    ('GetProductsRequest', 'filters'): '*ProductFilters',
    ('ListCreativesRequest', 'sort'): '*ListCreativesSort',
    ('PreviewCreativeRequest', 'inputs'): 'PreviewCreativeInput',
    ('PreviewCreativeRequest', 'requests'): 'PreviewCreativeBatchRequest',
    ('PreviewCreativeBatchRequest', 'inputs'): 'PreviewCreativeInput',
    ('ReportUsageRequest', 'adcp_major_version'): '*int',
    ('ReportUsageRequest', 'usage'): 'ReportUsageRecord',
    # Optional usage quantities: an explicit 0 (no impressions, no media spend, no
    # commissionable value) is a reported value, not an absent one, so these are
    # pointers.
    ('ReportUsageRecord', 'impressions'): '*int',
    ('ReportUsageRecord', 'media_spend'): '*float64',
    ('ReportUsageRecord', 'conversions'): '*float64',
    ('ReportUsageRecord', 'conversion_value'): '*float64',
    ('ReportUsageRecord', 'commissionable_value'): '*float64',
    ('ValidateInputRequest', 'targets'): 'ValidateInputTarget',
    ('ValidateInputResult', 'target'): 'ValidateInputResultTarget',
    ('ValidateInputResult', 'violations'): 'ValidateInputViolation',
    ('ValidateInputResult', 'warnings'): 'ValidateInputWarning',
    ('ForcedDirectiveSuccess', 'forced'): 'ForcedDirective',
    ('SyncPlansRequest', 'plans'): 'Plan',
    ('GetProductsResponse', 'proposals'): 'Proposal',
    ('RefineProposalsRequest', 'adcp_major_version'): '*int',
    ('RequestProposalsRequest', 'adcp_major_version'): '*int',
    ('DeclineProposalsRequest', 'adcp_major_version'): '*int',
    ('AcceptProposalRequest', 'adcp_major_version'): '*int',
    ('BuyProductsRequest', 'adcp_major_version'): '*int',
    ('ControlMediaBuyRequest', 'adcp_major_version'): '*int',
    ('ListProductsRequest', 'adcp_major_version'): '*int',
    # media-buy/product-fields.json: a non-empty array of the ProductField enum.
    ('ListProductsRequest', 'fields'): '[]ProductField',
    # Optional request numbers: an explicit 0 cap is not the same as no cap, so
    # these are pointers.
    ('AcceptProposalRequest', 'daily_budget_cap'): '*float64',
    ('BuyProductsRequest', 'daily_budget_cap'): '*float64',
    ('AcceptProposalRequest', 'total_budget'): '*MediaBuyBudget',
    ('BuyProductsRequest', 'total_budget'): '*MediaBuyBudget',
    ('ControlMediaBuyRequest', 'total_budget'): '*MediaBuyBudget',
    ('AcceptProposalRequest', 'io_acceptance'): '*IOAcceptance',
    ('CommittedMediaBuy', 'purchase_bindings'): 'PurchaseBinding',
    ('ProductPurchaseInput', 'format_option_refs'): '[]FormatOptionRef',
    ('ProductPurchaseInput', 'catalog_ids'): '[]string',
    ('ProductPurchaseInput', 'budget'): '*float64',
    ('ProductPurchaseInput', 'daily_budget_cap'): '*float64',
    ('ProductPurchaseInput', 'min_spend_target'): '*float64',
    ('ProductPurchaseInput', 'impressions'): '*float64',
    ('PackageControl', 'impressions'): '*float64',
    ('ProductPurchaseInput', 'pacing'): 'string',
    ('ProductPurchaseInput', 'audience_evidence_pins'): '[]AudienceEvidencePin',
    ('ProductPurchaseInput', 'performance_standards'): '[]CanonicalPerformanceStandard',
    # control_media_buy: these request properties have a null branch, and a typed
    # Go field decodes null like omission (daily_budget_cap's schema says "null
    # removes it"). So each stays `any` (see INTENTIONAL_ANY_FIELDS) instead of
    # the *float64/*string the generator would pick for a nullable type. The
    # struct's NullFields list sends the null (adcp/v3/sendfields.go).
    ('ControlMediaBuyRequest', 'daily_budget_cap'): 'any',
    ('ControlMediaBuyRequest', 'budget_cap_timezone'): 'any',
    ('PackageControl', 'budget'): 'any',
    ('PackageControl', 'daily_budget_cap'): 'any',
    ('PackageControl', 'min_spend_target'): 'any',
    ('RequestProposalsResponse', 'incomplete'): 'GetProductsIncompleteItem',
    ('DeclineProposalsResponse', 'results'): 'DeclineProposalResult',
    ('RefineProposalsRequest', 'refinements'): 'ProposalRefinement',
    ('ProposalRefinement', 'constraints'): '*RefinementConstraints',
    ('ProposalRefinement', 'criteria'): '*ProductDiscoveryCriteria',
    ('ProposalRefinement', 'product_changes'): 'map[string]string',
    ('ProposalRefinement', 'alternatives'): '*AlternativesRequest',
    ('RefinementConstraints', 'total_budget'): '*BudgetConstraint',
    ('BudgetConstraint', 'min'): '*float64',
    ('BudgetConstraint', 'max'): '*float64',
    ('RefinementConstraints', 'cpm'): '*CPMConstraint',
    ('RefinementConstraints', 'impressions'): '*ImpressionsConstraint',
    ('RefinementConstraints', 'flight'): '*FlightConstraint',
    ('RefineProposalsData', 'results'): 'RefinementResult',
    ('RefineProposalsData', 'products'): 'CanonicalProduct',
    ('RefinementResult', 'proposal'): '*CanonicalProposal',
    ('RefinementResult', 'proposals'): 'CanonicalProposal',
    ('RefinementResult', 'unsatisfied_product_changes'): 'map[string]string',
    ('PackageUpdate', 'keyword_targets_add'): 'KeywordTargetUpdate',
    ('PackageUpdate', 'keyword_targets_remove'): 'KeywordTargetRef',
    ('PackageUpdate', 'negative_keywords_add'): 'KeywordTargetRef',
    ('PackageUpdate', 'negative_keywords_remove'): 'KeywordTargetRef',
    ('MediaBuyDelivery', 'totals'): 'MediaBuyDeliveryTotals',
    ('MediaBuyDelivery', 'by_package'): 'PackageDelivery',
    ('GetMediaBuyDeliveryResponse', 'reporting_period'): 'ReportingPeriod',
    ('GetMediaBuyDeliveryResponse', 'aggregated_totals'): '*DeliveryAggregatedTotals',
    ('GetMediaBuyDeliveryResponse', 'media_buy_deliveries'): 'MediaBuyDelivery',
    ('Product', 'delivery_measurement'): '*ProductDeliveryMeasurement',
    ('Product', 'catalog_match'): '*ProductCatalogMatch',
    ('Product', 'signal_targeting_options'): 'ProductSignalTargetingOption',
    ('Account', 'credit_limit'): '*AccountCreditLimit',
    ('Account', 'setup'): '*AccountSetup',
    ('Account', 'governance_agents'): 'AccountGovernanceAgent',
    ('Account', 'reporting_bucket'): '*ReportingBucket',
    ('Targeting', 'geo_metros'): 'GeoMetroTarget',
    ('Targeting', 'geo_metros_exclude'): 'GeoMetroTarget',
    ('Targeting', 'geo_postal_areas'): 'PostalArea',
    ('Targeting', 'geo_postal_areas_exclude'): 'PostalArea',
    ('Targeting', 'geo_proximity'): 'GeoProximityTarget',
    ('GeoProximityTarget', 'lat'): '*float64',
    ('GeoProximityTarget', 'lng'): '*float64',
    ('GeoProximityTarget', 'travel_time'): '*GeoProximityTravelTime',
    ('GeoProximityTarget', 'radius'): '*GeoProximityRadius',
    ('GeoProximityTarget', 'geometry'): '*GeoProximityGeometry',
    ('Targeting', 'age_restriction'): '*AgeRestriction',
    ('Targeting', 'keyword_targets'): 'KeywordTarget',
    ('Targeting', 'negative_keywords'): 'NegativeKeywordTarget',
    ('BusinessEntity', 'address'): '*BusinessAddress',
    ('BusinessEntity', 'contacts'): 'BusinessContact',
    ('BusinessEntity', 'bank'): '*BankAccount',
    ('PushNotificationConfig', 'authentication'): '*LegacyWebhookAuthentication',
    ('ReportingWebhook', 'authentication'): 'LegacyWebhookAuthentication',
    ('Package', 'cancellation'): '*PackageCancellation',
    ('Package', 'committed_metrics'): 'CommittedMetric',
    ('CreativeFormat', 'accessibility'): '*CreativeFormatAccessibility',
    ('CreativeFormat', 'supported_macros'): 'string',
    ('Signal', 'range'): '*SignalRange',
    # 3.1 forward-compatible hints for auto-discovered referenced schemas.
    ('SignalListing', 'range'): '*SignalRange',
    ('GetSignalsResponse', 'signals'): 'GetSignalsResponseSignal',
    ('GetSignalsResponseSignal', 'range'): '*SignalRange',
    ('GetSignalsResponseSignal', 'taxonomy'): '*SignalTaxonomy',
    ('GetSignalsResponseSignal', 'onboarder'): '*SignalOnboarder',
    ('GetSignalsResponseSignal', 'modeling'): '*SignalModeling',
    ('GetSignalsResponseSignal', 'data_subject_rights'): '*SignalDataSubjectRights',
    ('GetSignalsResponseSignal', 'coverage_forecast'): '*SignalCoverageForecast',
    ('SignalCoverageForecast', 'points'): 'ForecastPoint',
    ('SignalCoverageForecast', 'scope'): 'SignalCoverageForecastScope',
    ('ProductSignalTargetingOption', 'range'): '*SignalRange',
    ('PackageSignalTargeting', 'min_value'): '*float64',
    ('PackageSignalTargeting', 'max_value'): '*float64',
    ('SignalTargetingExpression', 'min_value'): '*float64',
    ('SignalTargetingExpression', 'max_value'): '*float64',
    ('BuildCreativeSignalCondition', 'min_value'): '*float64',
    ('BuildCreativeSignalCondition', 'max_value'): '*float64',
    ('SignalTargetingRules', 'min_selected_signals'): '*int',
    ('CommittedMetric', 'qualifier'): '*MetricQualifier',
    ('DeliveryMetricAggregate', 'qualifier'): '*MetricQualifier',
    ('MissingMetric', 'qualifier'): '*MetricQualifier',
    ('NotificationConfig', 'authentication'): '*LegacyWebhookAuthentication',
    ('DeliveryTotals', 'quartile_data'): '*DeliveryQuartileData',
    ('DeliveryTotals', 'reach_window'): '*ReachWindow',
    ('PerformanceFeedback', 'measurement_period'): 'DatetimeRange',
    ('PlannedDelivery', 'geo'): '*PlannedDeliveryGeo',
    ('CreativeBrief', 'messaging'): '*CreativeBriefMessaging',
    ('CreativeBrief', 'compliance'): '*CreativeBriefCompliance',
    ('CreativeBriefCompliance', 'required_disclosures'): 'CreativeBriefDisclosure',
    ('EventCustomData', 'contents'): 'EventContentItem',
    ('PolicyCategoryDefinition', 'regulatory_frameworks'): 'PolicyRegulatoryFramework',
    ('UserMatch', 'uids'): 'UserMatchUID',
    ('MediaBuyDeliveryTotals', 'quartile_data'): '*DeliveryQuartileData',
    ('MediaBuyDeliveryTotals', 'reach_window'): '*ReachWindow',
    ('PackageDelivery', 'quartile_data'): '*DeliveryQuartileData',
    ('PackageDelivery', 'reach_window'): '*ReachWindow',
    ('PackageDelivery', 'missing_metrics'): 'MissingMetric',
    ('CreateMediaBuyRequest', 'total_budget'): '*MediaBuyBudget',
    ('CreateMediaBuyRequest', 'io_acceptance'): '*IOAcceptance',
    ('CreateMediaBuyRequest', 'artifact_webhook'): '*ArtifactWebhookConfig',
    ('ArtifactWebhookConfig', 'authentication'): 'LegacyWebhookAuthentication',
    ('ArtifactWebhookConfig', 'sampling_rate'): '*float64',
    ('GetMediaBuyDeliveryRequest', 'attribution_window'): '*DeliveryAttributionWindow',
    ('GetMediaBuyDeliveryRequest', 'reporting_dimensions'): '*DeliveryReportingDimensions',
    ('DeliveryAttributionWindow', 'post_click'): '*Duration',
    ('DeliveryAttributionWindow', 'post_view'): '*Duration',
    ('DeliveryReportingDimensions', 'geo'): '*DeliveryReportingGeoDimension',
    ('DeliveryReportingDimensions', 'device_type'): '*DeliveryReportingDimension',
    ('DeliveryReportingDimensions', 'device_platform'): '*DeliveryReportingDimension',
    ('DeliveryReportingDimensions', 'audience'): '*DeliveryReportingDimension',
    ('DeliveryReportingDimensions', 'placement'): '*DeliveryReportingDimension',
    ('DeliveryReportingGeoDimension', 'system'): 'string',
    ('CheckGovernanceRequest', 'delivery_metrics'): '*GovernanceDeliveryMetrics',
    ('GovernanceDeliveryMetrics', 'reporting_period'): 'GovernanceDeliveryReportingPeriod',
    ('GovernanceDeliveryMetrics', 'spend'): '*float64',
    ('GovernanceDeliveryMetrics', 'cumulative_spend'): '*float64',
    ('GovernanceDeliveryMetrics', 'impressions'): '*int',
    ('GovernanceDeliveryMetrics', 'cumulative_impressions'): '*int',
    ('GovernanceDeliveryMetrics', 'audience_distribution'): '*GovernanceAudienceDistribution',
    ('ReportPlanOutcomeRequest', 'seller_response'): '*ReportPlanOutcomeSellerResponse',
    ('ReportPlanOutcomeSellerResponse', 'committed_budget'): '*float64',
    ('ReportPlanOutcomeSellerResponse', 'packages'): 'ReportPlanOutcomeSellerPackage',
    ('ReportPlanOutcomeSellerPackage', 'budget'): '*float64',
    ('ReportPlanOutcomeRequest', 'delivery'): '*ReportPlanOutcomeDelivery',
    ('ReportPlanOutcomeDelivery', 'reporting_period'): '*ReportPlanOutcomeDeliveryReportingPeriod',
    ('ReportPlanOutcomeDelivery', 'impressions'): '*int',
    ('ReportPlanOutcomeDelivery', 'spend'): '*float64',
    ('ReportPlanOutcomeDelivery', 'cpm'): '*float64',
    ('ReportPlanOutcomeDelivery', 'viewability_rate'): '*float64',
    ('ReportPlanOutcomeDelivery', 'completion_rate'): '*float64',
    ('ReportPlanOutcomeRequest', 'error'): '*ReportPlanOutcomeError',
    ('ReportPlanOutcomeResponse', 'plan_summary'): '*ReportPlanOutcomePlanSummary',
    ('ReportPlanOutcomePlanSummary', 'total_committed'): '*float64',
    ('ReportPlanOutcomePlanSummary', 'budget_remaining'): '*float64',
    ('PolicyEntry', 'exemplars'): '*PolicyExemplars',
    ('PolicyExemplars', 'pass'): 'PolicyExemplar',
    ('PolicyExemplars', 'fail'): 'PolicyExemplar',
    ('GetProductsResponse', 'incomplete'): 'GetProductsIncompleteItem',
    ('GetProductsIncompleteItem', 'estimated_wait'): '*Duration',
    # list_products: scope has no `proposals` value here, so the item is its own
    # type and not GetProductsIncompleteItem.
    ('ListProductsResponse', 'incomplete'): 'ListProductsIncompleteItem',
    ('ListProductsIncompleteItem', 'estimated_wait'): '*Duration',
    ('SyncPlansResponse', 'plans'): 'SyncPlansPlan',
    ('SyncPlansPlan', 'categories'): 'SyncPlansPlanCategory',
    ('SyncPlansPlan', 'resolved_policies'): 'SyncPlansResolvedPolicy',
    ('SyncPlansResolvedPolicy', 'enforcement'): 'PolicyEnforcement',
    ('CheckGovernanceResponse', 'findings'): 'CheckGovernanceFinding',
    ('CheckGovernanceFinding', 'severity'): 'EscalationSeverity',
    ('CheckGovernanceFinding', 'confidence'): '*float64',
    ('ReportPlanOutcomeResponse', 'findings'): 'ReportPlanOutcomeFinding',
    ('ReportPlanOutcomeFinding', 'severity'): 'EscalationSeverity',
    ('CheckGovernanceResponse', 'conditions'): 'CheckGovernanceCondition',
    ('GetPlanAuditLogsResponse', 'plans'): 'PlanAuditLog',
    ('PlanAuditLog', 'budget'): 'PlanAuditBudget',
    ('PlanAuditLog', 'channel_allocation'): 'map[string]PlanAuditChannelAllocation',
    ('PlanAuditLog', 'summary'): 'PlanAuditSummary',
    ('PlanAuditLog', 'entries'): 'PlanAuditEntry',
    ('PlanAuditLog', 'governed_actions'): 'PlanAuditGovernedAction',
    ('PlanAuditBudget', 'authorized'): '*float64',
    ('PlanAuditBudget', 'committed'): '*float64',
    ('PlanAuditBudget', 'remaining'): '*float64',
    ('PlanAuditBudget', 'utilization_pct'): '*float64',
    ('PlanAuditChannelAllocation', 'committed'): '*float64',
    ('PlanAuditChannelAllocation', 'pct'): '*float64',
    ('PlanAuditSummary', 'checks_performed'): '*int',
    ('PlanAuditSummary', 'outcomes_reported'): '*int',
    ('PlanAuditSummary', 'statuses'): '*PlanAuditStatusCounts',
    ('PlanAuditSummary', 'findings_count'): '*int',
    ('PlanAuditSummary', 'escalations'): 'PlanAuditEscalation',
    ('PlanAuditSummary', 'drift_metrics'): '*PlanAuditDriftMetrics',
    ('PlanAuditStatusCounts', 'approved'): '*int',
    ('PlanAuditStatusCounts', 'denied'): '*int',
    ('PlanAuditStatusCounts', 'conditions'): '*int',
    ('PlanAuditStatusCounts', 'human_reviewed'): '*int',
    ('PlanAuditDriftMetrics', 'escalation_rate'): '*float64',
    ('PlanAuditDriftMetrics', 'auto_approval_rate'): '*float64',
    ('PlanAuditDriftMetrics', 'human_override_rate'): '*float64',
    ('PlanAuditDriftMetrics', 'mean_confidence'): '*float64',
    ('PlanAuditDriftMetrics', 'thresholds'): '*PlanAuditDriftThresholds',
    ('PlanAuditDriftThresholds', 'escalation_rate_max'): '*float64',
    ('PlanAuditDriftThresholds', 'escalation_rate_min'): '*float64',
    ('PlanAuditDriftThresholds', 'auto_approval_rate_max'): '*float64',
    ('PlanAuditDriftThresholds', 'human_override_rate_max'): '*float64',
    ('PlanAuditEntry', 'verdict'): '*GovernanceDecision',
    ('PlanAuditEntry', 'mode'): 'GovernanceMode',
    ('PlanAuditEntry', 'findings'): 'PlanAuditFinding',
    ('PlanAuditEntry', 'outcome'): 'OutcomeType',
    ('PlanAuditEntry', 'committed_budget'): '*float64',
    ('PlanAuditEntry', 'purchase_type'): 'PurchaseType',
    ('PlanAuditFinding', 'severity'): 'EscalationSeverity',
    ('PlanAuditFinding', 'confidence'): '*float64',
    ('PlanAuditGovernedAction', 'purchase_type'): 'PurchaseType',
    ('SyncGovernanceSuccess', 'accounts'): 'SyncGovernanceAccountResult',
    ('SyncGovernanceAccountResult', 'governance_agents'): 'SyncGovernanceAgentResult',
    ('ListCreativeFormatsResponse', 'creative_agents'): 'CreativeAgentRef',
    ('BuildCreativeRequest', 'preview_inputs'): 'BuildCreativePreviewInput',
    ('BuildCreativeRequest', 'max_spend'): '*BuildCreativeMaxSpend',
    ('BuildCreativeRequest', 'variant_axis'): '*BuildCreativeVariantAxis',
    ('BuildCreativeRequest', 'signal_conditions'): 'BuildCreativeSignalCondition',
    ('GetMediaBuysRequest', 'status_filter'): '*MediaBuyStatusFilter',
    ('GetMediaBuyDeliveryRequest', 'status_filter'): '*MediaBuyStatusFilter',
    ('GetCollectionListRequest', 'pagination'): '*CollectionRequestPagination',
    ('CollectionListChangedWebhook', 'change_summary'): '*CollectionChangeSummary',
    ('PropertyListChangedWebhook', 'change_summary'): '*PropertyChangeSummary',
    ('GetProductsRequest', 'refine'): 'GetProductsRefineItem',
    ('GetProductsResponse', 'refinement_applied'): 'GetProductsRefinementAppliedItem',
    ('ArtifactWebhookPayload', 'pagination'): '*ArtifactWebhookPagination',
    ('ArtifactWebhookPayload', 'artifacts'): 'ArtifactWebhookArtifact',
    ('RightsConstraint', 'rights_agent'): 'RightsAgentRef',
    ('Product', 'product_card'): '*ProductCard',
    ('Product', 'product_card_detailed'): '*ProductCardDetailed',
    ('ProductFilters', 'required_vendor_metrics'): 'RequiredVendorMetric',
    ('ForecastPoint', 'dimensions'): '[]ForecastPointDimension',
    ('ForecastPoint', 'viewability'): '*ForecastViewability',
    ('ReportingCapabilities', 'vendor_metrics'): 'ReportingVendorMetric',
    ('CreativePolicy', 'provenance_requirements'): '*CreativeProvenanceRequirements',
    ('CreativePolicy', 'accepted_verifiers'): 'CreativeAcceptedVerifier',
    ('CreativeFormat', 'format_card'): '*CreativeFormatCard',
    ('CreativeFormat', 'format_card_detailed'): '*CreativeFormatCardDetailed',
    ('CreativeAsset', 'provenance'): '*Provenance',
    ('CreativeManifest', 'provenance'): '*Provenance',
    ('Provenance', 'ai_tool'): '*ProvenanceAITool',
    ('Artifact', 'metadata'): '*ArtifactMetadata',
    ('Artifact', 'identifiers'): '*ArtifactIdentifiers',
    ('ComplyTestControllerRequest', 'params'): 'map[string]any',
    ('Provenance', 'declared_by'): '*ProvenanceDeclaredBy',
    ('Provenance', 'c2pa'): '*ProvenanceC2PA',
    ('Provenance', 'disclosure'): '*ProvenanceDisclosure',
    ('Provenance', 'verification'): 'ProvenanceVerification',
    ('Provenance', 'embedded_provenance'): 'ProvenanceEmbeddedProvenance',
    ('Provenance', 'watermarks'): 'ProvenanceWatermark',
    ('ProvenanceEmbeddedProvenance', 'verify_agent'): '*ProvenanceVerifyAgent',
    ('ProvenanceWatermark', 'verify_agent'): '*ProvenanceVerifyAgent',
    ('ProvenanceDisclosure', 'jurisdictions'): 'ProvenanceDisclosureJurisdiction',
    ('ProvenanceDisclosureJurisdiction', 'render_guidance'): '*ProvenanceDisclosureRenderGuidance',
    ('Product', 'installments'): 'Installment',
    ('Proposal', 'total_budget_guidance'): '*ProposalBudgetGuidance',
    ('InsertionOrder', 'terms'): '*InsertionOrderTerms',
    ('InsertionOrderTerms', 'total_budget'): '*InsertionOrderBudget',
    ('Installment', 'derivative_of'): '*InstallmentDerivative',
    ('Product', 'metric_optimization'): '*ProductMetricOptimization',
    ('Product', 'conversion_tracking'): '*ProductConversionTracking',
    ('Product', 'trusted_match'): '*ProductTrustedMatch',
    ('Product', 'material_submission'): '*ProductMaterialSubmission',
    ('ProductTrustedMatch', 'providers'): 'ProductTrustedMatchProvider',
    ('ProductFilters', 'budget_range'): '*ProductFilterBudgetRange',
    ('ProductFilters', 'metros'): 'ProductFilterMetro',
    ('ProductFilters', 'trusted_match'): '*ProductFilterTrustedMatch',
    ('ProductFilters', 'required_features'): 'map[string]any',
    ('ProductFilters', 'required_geo_targeting'): 'ProductFilterGeoTargetingRequirement',
    ('ProductFilters', 'postal_areas'): 'PostalArea',
    ('ProductFilters', 'geo_proximity'): 'ProductFilterGeoProximity',
    ('ProductOfferFilters', 'availability_horizon'): '*ProductOfferFilterAvailabilityHorizon',
    ('ProductOfferFilters', 'metros'): 'ProductOfferFilterMetro',
    ('ProductOfferFilters', 'trusted_match'): '*ProductOfferFilterTrustedMatch',
    ('ProductOfferFilters', 'geo_proximity'): '[]GeoProximityTarget',
    ('ProductOfferFilters', 'required_performance_standards'): 'ProductOfferFilterPerformanceStandard',
    ('ProductOfferFilters', 'required_vendor_metrics'): 'ProductOfferFilterVendorMetric',
    ('ProductOfferFilterTrustedMatch', 'providers'): 'ProductOfferFilterTrustedMatchProvider',
    ('ProductFilters', 'keywords'): 'ProductFilterKeyword',
    ('ProductFilterBudgetRange', 'min'): '*float64',
    ('ProductFilterBudgetRange', 'max'): '*float64',
    ('ProductFilterTrustedMatch', 'providers'): 'ProductFilterTrustedMatchProvider',
    ('ProductFilterGeoProximity', 'lat'): '*float64',
    ('ProductFilterGeoProximity', 'lng'): '*float64',
    ('ProductFilterGeoProximity', 'travel_time'): '*ProductFilterTravelTime',
    ('ProductFilterGeoProximity', 'radius'): '*ProductFilterRadius',
    ('ProductFilterGeoProximity', 'geometry'): '*ProductFilterGeometry',
    ('SignalTargeting', 'min_value'): '*float64',
    ('SignalTargeting', 'max_value'): '*float64',
    ('Signal', 'taxonomy'): '*SignalTaxonomy',
    ('Signal', 'onboarder'): '*SignalOnboarder',
    ('Signal', 'modeling'): '*SignalModeling',
    ('Signal', 'data_subject_rights'): '*SignalDataSubjectRights',
    ('SignalTaxonomy', 'values'): 'SignalTaxonomyValue',
    ('SignalTaxonomy', 'value_mappings'): 'SignalTaxonomyValueMapping',
    ('SignalModeling', 'seed_source'): '*SignalModelingSeedSource',
    ('SignalModeling', 'disclosure'): '*SignalModelingDisclosure',
    ('SignalModelingDisclosure', 'jurisdictions'): 'SignalModelingDisclosureJurisdiction',
    ('SignalDataSubjectRights', 'channels'): 'SignalDataSubjectRightsChannel',
    ('PriceBreakdown', 'adjustments'): 'PriceAdjustment',
    ('CreativeFormat', 'disclosure_capabilities'): 'CreativeFormatDisclosureCapability',
    ('CreativeAsset', 'inputs'): 'CreativeAssetInput',
    ('Targeting', 'store_catchments'): 'TargetingStoreCatchment',
    ('DeliveryTotals', 'by_event_type'): 'DeliveryEventTypeMetrics',
    ('DeliveryTotals', 'dooh_metrics'): '*DeliveryDOOHMetrics',
    ('DeliveryTotals', 'viewability'): '*DeliveryViewability',
    ('DeliveryTotals', 'by_action_source'): 'DeliveryActionSourceMetrics',
    ('DeliveryDOOHMetrics', 'venue_breakdown'): 'DeliveryDOOHVenueBreakdown',
    ('MediaBuyDeliveryTotals', 'by_event_type'): 'DeliveryEventTypeMetrics',
    ('MediaBuyDeliveryTotals', 'dooh_metrics'): '*DeliveryDOOHMetrics',
    ('MediaBuyDeliveryTotals', 'viewability'): '*DeliveryViewability',
    ('MediaBuyDeliveryTotals', 'by_action_source'): 'DeliveryActionSourceMetrics',
    ('MediaBuyDelivery', 'windows'): 'DeliveryWindow',
    ('MediaBuyDelivery', 'daily_breakdown'): 'MediaBuyDailyBreakdown',
    ('DeliveryWindow', 'by_package'): 'DeliveryWindowPackage',
    ('DeliveryWindow', 'totals'): '*DeliveryTotals',
    ('PackageDelivery', 'by_event_type'): 'DeliveryEventTypeMetrics',
    ('PackageDelivery', 'dooh_metrics'): '*DeliveryDOOHMetrics',
    ('PackageDelivery', 'viewability'): '*DeliveryViewability',
    ('PackageDelivery', 'by_action_source'): 'DeliveryActionSourceMetrics',
    ('PackageDelivery', 'by_catalog_item'): 'PackageCatalogItemDelivery',
    ('PackageDelivery', 'by_creative'): 'PackageCreativeDelivery',
    ('PackageDelivery', 'by_keyword'): 'PackageKeywordDelivery',
    ('PackageDelivery', 'by_geo'): 'PackageGeoDelivery',
    ('PackageDelivery', 'by_device_type'): 'PackageDeviceTypeDelivery',
    ('PackageDelivery', 'by_device_platform'): 'PackageDevicePlatformDelivery',
    ('PackageDelivery', 'by_audience'): 'PackageAudienceDelivery',
    ('PackageDelivery', 'by_placement'): 'PackagePlacementDelivery',
    ('PackageDelivery', 'daily_breakdown'): 'PackageDailyBreakdown',
    ('ProductCardDetailed', 'specifications'): 'ProductCardSpecification',
    ('GetAdcpCapabilitiesResponse', 'adcp'): 'ADCPVersion',
    ('GetAdcpCapabilitiesResponse', 'account'): 'AccountCapabilities',
    ('GetAdcpCapabilitiesResponse', 'media_buy'): 'MediaBuyCapabilities',
    ('GetAdcpCapabilitiesResponse', 'signals'): 'SignalsCapabilities',
    ('GetAdcpCapabilitiesResponse', 'governance'): 'GovernanceCapabilities',
    ('GetAdcpCapabilitiesResponse', 'sponsored_intelligence'): 'SICapabilities',
    ('GetAdcpCapabilitiesResponse', 'brand'): 'BrandCapabilities',
    ('GetAdcpCapabilitiesResponse', 'creative'): 'CreativeCapabilities',
    ('GetAdcpCapabilitiesResponse', 'request_signing'): 'RequestSigningCapabilities',
    ('GetAdcpCapabilitiesResponse', 'webhook_signing'): 'WebhookSigningCapabilities',
    ('GetAdcpCapabilitiesResponse', 'identity'): 'IdentityCapabilities',
    ('GetAdcpCapabilitiesResponse', 'compliance_testing'): 'ComplianceTestingCapabilities',
    ('GetAdcpCapabilitiesResponse', 'wholesale_feed_versioning'): '*CapabilitiesWholesaleFeedVersioning',
    ('GetAdcpCapabilitiesResponse', 'wholesale_feed_webhooks'): '*CapabilitiesWholesaleFeedWebhooks',
    ('ListAccountsResponse', 'accounts'): 'AccountWithAuthorization',
    ('AccountWithAuthorization', 'credit_limit'): '*AccountCreditLimit',
    ('AccountWithAuthorization', 'setup'): '*AccountSetup',
    ('AccountWithAuthorization', 'governance_agents'): 'AccountGovernanceAgent',
    ('AccountWithAuthorization', 'reporting_bucket'): '*ReportingBucket',
    ('AccountWithAuthorization', 'authorization'): '*AccountAuthorization',
    ('PackageInput', 'committed_metrics'): 'RequestedCommittedMetric',
    ('RequestedCommittedMetric', 'qualifier'): '*MetricQualifier',
    ('DeliveryAggregatedTotals', 'metric_aggregates'): 'DeliveryMetricAggregate',
    ('GetProductsResponse', 'filter_diagnostics'): '*GetProductsFilterDiagnostics',
    ('GetProductsFilterDiagnostics', 'excluded_by'): 'map[string]FilterExclusionDiagnostic',
    ('GetSignalsResponse', 'incomplete'): 'GetSignalsIncompleteItem',
    ('ProvenanceAuditObservationsSuccess', 'audit_observations'): 'AuditObservation',
    ('AuditObservation', 'details'): '*AuditObservationDetails',
    ('AuditObservationDetails', 'claimed_value'): 'AuditObservationClaimedValue',
    ('UpstreamTrafficSuccess', 'recorded_calls'): 'UpstreamRecordedCall',
    ('UpstreamRecordedCall', 'identifier_match_proofs'): 'IdentifierMatchProof',
    # format.json: renders[] and assets[] are oneOf items. Map to hand-written
    # Render/AssetSlot so reference-agent code can keep using typed literals.
    ('CreativeFormat', 'renders'): 'Render',
    ('CreativeFormat', 'assets'): 'AssetSlot',
    ('GetMediaBuysResponse', 'media_buys'): 'MediaBuyData',
    ('Package', 'optimization_goals'): 'OptimizationGoal',
    ('PackageInput', 'optimization_goals'): 'OptimizationGoal',
    ('PackageUpdate', 'optimization_goals'): 'OptimizationGoal',
    # Optional numeric policy: use a pointer only when omission and explicit
    # zero are both valid and semantically distinct. value_factor defaults to 1
    # and explicit 0 zeroes this event source. view_duration_seconds has
    # exclusiveMinimum: 0, so explicit 0 is invalid and the hand-written
    # OptimizationGoal field intentionally stays float64.
    ('CreativeAsset', 'weight'): '*float64',
    ('KeywordTarget', 'bid_price'): '*float64',
    ('CanonicalKeywordTarget', 'bid_price'): '*float64',
    ('AudienceSelector', 'min_value'): '*float64',
    ('AudienceSelector', 'max_value'): '*float64',
    ('ForecastPoint', 'budget'): '*float64',
    ('OptimizationGoalEventSource', 'value_factor'): '*float64',
    ('PackageInput', 'bid_price'): '*float64',
    ('PackageInput', 'budget'): '*float64',
    ('PackageInput', 'impressions'): '*float64',
    ('DemographicAgeRange', 'min'): '*int',
    ('DemographicAgeRange', 'max'): '*int',
    ('PackageUpdate', 'budget'): '*float64',
    ('PackageUpdate', 'bid_price'): '*float64',
    ('PackageUpdate', 'impressions'): '*float64',
    ('KeywordTargetUpdate', 'bid_price'): '*float64',
}

# AdCP 3.3 fields whose target is a local definition, an inline object or a
# schema the generator cannot name from the $ref alone.
INLINE_TYPE_HINTS.update({
    ('OpportunityContext', 'later_proposals'): '*OpportunityLaterProposals',
    ('DoohInventorySummary', 'venue_counts'): 'DoohVenueCount',
    ('CanonicalInstallment', 'derivative_of'): '*CanonicalInstallmentDerivation',
    ('CanonicalInstallmentRef', 'collection_ref'): 'CanonicalCollectionRef',
    ('BusinessCalendar', 'working_periods'): 'BusinessCalendarWorkingPeriod',
    ('AccountRequestRecord', 'requested'): 'AccountRequestRequested',
    ('ResponseCollection', 'related_collections'): 'CollectionRelatedCollection',
    ('ResponseCollection', 'sample_content'): 'PublishedPostAsset',
    ('ResponseCollection', 'distribution'): 'CollectionDistribution',
    ('ResponseCollection', 'deadline_policy'): '*DeadlinePolicy',
    # hold-policy.json's positive_duration is a local definition: a string.
    ('HoldPolicy', 'min_duration'): 'string',
    ('HoldPolicy', 'max_duration'): 'string',
    ('HoldPolicy', 'max_total_duration'): 'string',
    ('VendorMetricProvenance', 'vendor'): 'BrandReference',
    ('VendorMetricProvenance', 'metric_id'): 'string',
    ('VendorMetricProvenance', 'qualifier'): '*MetricQualifier',
    ('InstallmentChange', 'installment_ref'): 'CanonicalInstallmentRef',
    ('ProposalRefinement', 'installment_changes'): '[]InstallmentChange',
    ('CanonicalProposal', 'holds'): 'CanonicalProposalHold',
    ('RefinementResult', 'unsatisfied_installment_changes'): 'RefinementUnsatisfiedInstallmentChange',
    ('RefinementUnsatisfiedInstallmentChange', 'installment_ref'): 'CanonicalInstallmentRef',
    ('DeliveryDOOHMetrics', 'basis_metric'): '*DeliveryDOOHBasisMetric',
    ('GetAdcpCapabilitiesResponse', 'business_calendars'): 'BusinessCalendar',
    ('ListAccountsResponse', 'account_requests'): 'AccountRequestRecord',
    ('ListProductsResponse', 'collections'): 'ResponseCollection',
    ('RequestProposalsResponse', 'collections'): 'ResponseCollection',
    ('RefineProposalsData', 'collections'): 'ResponseCollection',
    ('ListProductsResponse', 'execution_readiness'): '*ListProductsExecutionReadiness',
    ('Destination', 'delivery_method'): '*DestinationDeliveryMethod',
    ('CollectionDistribution', 'identifiers'): 'CollectionDistributionIdentifier',
    ('DeadlinePolicy', 'material_stages'): 'DeadlinePolicyMaterialStage',
    ('PublishedPostAsset', 'identity_ref'): '*PublishedPostIdentityRef',
    ('PublishedPostAsset', 'reference_authorization'): '*PublishedPostReferenceAuthorization',
    ('DeliveryDOOHBasisMetric', 'vendor'): 'BrandReference',
    ('DeliveryDOOHBasisMetric', 'metric_id'): 'string',
    ('DeliveryDOOHBasisMetric', 'qualifier'): '*MetricQualifier',
    ('ListProductsExecutionReadiness', 'products'): 'map[string]any',
})

# Every delivery row that carries print metrics and measurement provenance.
for _provenance_type in (
    'DeliveryTotals',
    'DeliveryWindowPackage',
    'MediaBuyDeliveryTotals',
    'PackageDelivery',
    'PackageCatalogItemDelivery',
    'PackageCreativeDelivery',
    'PackageKeywordDelivery',
    'PackageGeoDelivery',
    'PackageDeviceTypeDelivery',
    'PackageDevicePlatformDelivery',
    'PackageAudienceDelivery',
    'PackagePlacementDelivery',
):
    INLINE_TYPE_HINTS.update({
        (_provenance_type, 'print_metrics'): '*DeliveryPrintMetrics',
        (_provenance_type, 'vendor_metric_provenance'): 'VendorMetricProvenance',
    })


for _delivery_metric_type in (
    'PackageCatalogItemDelivery',
    'PackageCreativeDelivery',
    'PackageKeywordDelivery',
    'PackageGeoDelivery',
    'PackageDeviceTypeDelivery',
    'PackageDevicePlatformDelivery',
    'PackageAudienceDelivery',
    'PackagePlacementDelivery',
    'DeliveryWindowPackage',
):
    INLINE_TYPE_HINTS.update({
        (_delivery_metric_type, 'by_event_type'): 'DeliveryEventTypeMetrics',
        (_delivery_metric_type, 'quartile_data'): '*DeliveryQuartileData',
        (_delivery_metric_type, 'dooh_metrics'): '*DeliveryDOOHMetrics',
        (_delivery_metric_type, 'viewability'): '*DeliveryViewability',
        (_delivery_metric_type, 'by_action_source'): 'DeliveryActionSourceMetrics',
        (_delivery_metric_type, 'reach_window'): '*ReachWindow',
    })

# Initial allowlist for generated `any` fallbacks that are intentional protocol
# escape hatches rather than generator gaps. The coverage report still includes
# them, but marks them as allowed so CI can later fail only on unreviewed `any`.
INTENTIONAL_ANY_FIELD_NAMES = {
    'context',
    'ext',
    'payload',
}

INTENTIONAL_ANY_FIELDS = {
    ('CreativeFormat', 'delivery'): 'delivery specs are format-specific',
    ('CreativeAsset', 'assets'): 'asset payload shape depends on asset type',
    ('CreativeManifest', 'assets'): 'asset payload shape depends on asset type',
    ('ProductCard', 'manifest'): 'visual card manifest shape is format-defined',
    ('ProductCardDetailed', 'manifest'): 'visual card manifest shape is format-defined',
    ('CreativeFormatCard', 'manifest'): 'visual card manifest shape is format-defined',
    ('CreativeFormatCardDetailed', 'manifest'): 'visual card manifest shape is format-defined',
    ('LogEventRequest', 'events'): 'event payloads are seller/buyer-defined',
    ('Catalog', 'items'): 'inline catalog item schema depends on catalog type',
    ('CatalogFieldMapping', 'value'): 'catalog static literal values can be strings, numbers, booleans, arrays, or objects',
    ('CatalogFieldMapping', 'default'): 'catalog fallback literal values can be strings, numbers, booleans, arrays, or objects',
    ('MCPWebhookPayload', 'result'): 'core/async-response-data.json is a task-specific response union',
    ('ProductFilterGeometry', 'coordinates'): 'GeoJSON coordinates are shape-dependent for Polygon/MultiPolygon',
    ('GeoProximityGeometry', 'coordinates'): 'GeoJSON coordinates are shape-dependent for Polygon/MultiPolygon',
    ('SimulationSuccess', 'simulated'): 'test-controller simulation payload is scenario-specific',
    ('SimulationSuccess', 'cumulative'): 'test-controller cumulative state is scenario-specific',
    ('CheckGovernanceRequest', 'payload'): 'governance can evaluate different protocol payloads',
    ('CheckGovernanceFinding', 'details'): 'governance finding details are structured but category-specific',
    ('ReportPlanOutcomeFinding', 'details'): 'outcome finding details are structured but category-specific',
    ('RequestProposalsResponse', 'purchase_continuation'): 'deprecated 3.x projection-only coordinator state that a native 3.2 seller must not emit; removed in 4.0',
    ('CommittedMediaBuy', 'warnings'): 'core/warning.json is open (additionalProperties: true) and its free-form details has no reviewed Go type; CreateMediaBuySuccess.warnings stays []any for the same reason, so the two move together',
    ('BuyProductsRequest', 'budget_allocation'): 'core/canonical-budget-allocation.json is a discriminated oneOf (fixed, seller_optimized) whose seller_optimized branch references core/canonical-optimization-goal.json, which is not generated',
    ('BuyProductsRequest', 'bidding'): 'core/bidding-policy.json is not generated: cost_per and roas are inline objects with no Go type yet; CreateMediaBuyRequest.bidding stays any too',
    ('ControlMediaBuyRequest', 'daily_budget_cap'): 'type is [number, null] and null removes the cap; a typed field decodes null like omission, so it stays dynamic and the NullFields list of the struct sends the null',
    ('ControlMediaBuyRequest', 'budget_cap_timezone'): 'type is [string, null] and null restores the default timezone; a typed field decodes null like omission, so it stays dynamic and the NullFields list of the struct sends the null',
    ('ControlMediaBuyRequest', 'frequency_cap'): 'anyOf core/media-buy-frequency-cap.json or null, and null removes the cap; left dynamic; the NullFields list of the struct sends the null',
    ('ControlMediaBuyRequest', 'bidding'): 'anyOf core/bidding-policy.json or null; left dynamic; the NullFields list of the struct sends the null (core/bidding-policy.json is not generated either)',
    ('ControlMediaBuyRequest', 'budget_allocation'): 'core/canonical-budget-allocation.json is a discriminated oneOf (fixed, seller_optimized) whose seller_optimized branch references core/canonical-optimization-goal.json, which is not generated',
    ('PackageControl', 'budget'): 'type is [number, null]; the schema does not say what null means here (daily_budget_cap says null removes it), and a typed field decodes null like omission, so it stays dynamic and the NullFields list of the struct sends the null',
    ('PackageControl', 'daily_budget_cap'): 'type is [number, null] and null removes the cap; a typed field decodes null like omission, so it stays dynamic and the NullFields list of the struct sends the null',
    ('PackageControl', 'min_spend_target'): 'type is [number, null]; the schema does not say what null means here (daily_budget_cap says null removes it), and a typed field decodes null like omission, so it stays dynamic and the NullFields list of the struct sends the null',
    ('PackageControl', 'bidding'): 'anyOf core/bidding-policy.json or null; left dynamic; the NullFields list of the struct sends the null (core/bidding-policy.json is not generated either)',
    ('PackageControl', 'targeting_overlay'): 'core/targeting-input.json three-state (omit/value/null-clear) encoding has no typed Go field yet; left dynamic, and ClearField sends the null',
    ('PackageControl', 'optimization_goals'): 'core/canonical-optimization-goal.json is a discriminated oneOf whose target, target_frequency and event_sources are inline objects with no Go type yet',
    ('ControlApplied', 'warnings'): 'core/warning.json is open (additionalProperties: true) and its free-form details has no reviewed Go type; CreateMediaBuySuccess.warnings stays []any for the same reason, so the two move together',
    ('ProductPurchaseInput', 'pricing'): 'core/canonical-pricing-option.json is not generated: its free-form parameters object has no reviewed Go type',
    ('ProductPurchaseInput', 'bidding'): 'core/bidding-policy.json is not generated: cost_per and roas are inline objects with no Go type yet; PackageInput.bidding stays any too',
    ('ProductPurchaseInput', 'targeting_overlay'): 'core/targeting-input.json three-state (omit/value/null-clear) encoding has no typed Go field yet; left dynamic, and ClearField sends the null',
    ('ProductPurchaseInput', 'optimization_goals'): 'core/canonical-optimization-goal.json is a discriminated oneOf whose target, target_frequency and event_sources are inline objects with no Go type yet',
    ('ProductAudienceEvidenceRequirements', 'accepted_attestation_issuers'): 'accepted_attestation_issuers items are a discriminated oneOf (brand/agent/origin) with no Go union type yet',
    ('CanonicalMediaBuyFeatures', 'bidding_policy'): 'core/bidding-policy-capability.json is not generated: its scope_capability/policy_profile shapes are local definitions whose supported_combinations items are a oneOf with no Go type yet',
    ('ProductPurchaseInput', 'measurement_terms'): 'core/canonical-measurement-terms.json is not generated: billing_measurement and makegood_policy are inline objects with no Go type yet',
    ('ValidateInputViolation', 'expected'): 'validate_input expected values are untyped: a string, a number or a range',
    ('ValidateInputViolation', 'predicted'): 'validate_input predicted values are untyped: a string, a number or a range',
    ('ValidateInputViolation', 'retry_with'): 'validate_input retry hints are advisory, platform-shaped input',
    # 3.1 forward-compatible allowances for auto-discovered referenced schemas.
    ('ProductFormatDeclaration', 'params'): 'canonical format parameters are schema-specific',
    ('VendorMetricValue', 'breakdown'): 'vendor metric breakdowns are vendor-defined',
    ('ForecastVendorMetricValue', 'breakdown'): 'vendor metric breakdowns are vendor-defined',
    ('Package', 'params'): 'package params are product/seller-specific',
    ('PackageInput', 'params'): 'package params are product/seller-specific',
    ('PerformanceFeedback', 'metric'): 'performance feedback metric payloads are metric-specific',
    ('ForecastPointDimension', 'signal_value'): 'forecast signal dimension values are signal-type-specific',
    ('AuditObservationDetails', 'observed_value'): 'audit observation values may be boolean, number, string, or null',
    ('AccountAuthorization', 'scope_name'): 'scope names are standard or custom-prefixed strings',
    ('GetAdcpCapabilitiesResponse', 'measurement'): 'measurement capabilities are vendor catalog payloads',
    ('GetProductsResponse', 'extensions'): 'response extensions are seller-defined extension payloads',
    ('FilterExclusionDiagnostic', 'values'): 'filter diagnostic values are filter-specific strings or objects',
    ('ComplyTestControllerRequest', 'account'): 'compliance controller account selectors are scenario-specific',
    ('Artifact', 'assets'): 'artifact assets are a discriminated content union',
    ('ArtifactMetadata', 'open_graph'): 'Open Graph metadata accepts arbitrary protocol properties',
    ('ArtifactMetadata', 'twitter_card'): 'Twitter Card metadata accepts arbitrary card properties',
    ('ArtifactMetadata', 'json_ld'): 'JSON-LD entries are schema.org objects with arbitrary properties',
    ('ComplyTestControllerRequest', 'params'): 'compliance controller params are scenario-specific and must preserve explicit scalar values',
    ('BuildCreativeRequest', 'config'): 'build-creative-request config is a free-form transformer render map (type:object, additionalProperties only, no defined properties); legal keys are dynamic per transformer',
    ('BuildCreativeRequest', 'evaluator'): 'core/evaluator-spec.json is an experimental oneOf union (exemplar/identifier/agent forms, mutually exclusive) with additionalProperties:true; flattening would lose the union constraint, so it stays an open escape hatch',
    ('BuildCreativeVariantAxis', 'values'): 'variant_axis.values items are schema-open ({}) — caller-fixed axis values are typed per dimension (string voices, etc.), so the element type is intentionally any',
    ('GeoBreakdownSupport', 'postal_area'): 'core/postal-area-support.json is an open propertyNames-constrained map keyed by arbitrary ISO country codes (and deprecated legacy aliases) with mixed value types (arrays of postal-system enums vs deprecated boolean aliases); it has no clean closed struct',
    ('ProductFilters', 'required_features'): '3.2 feature filters mix boolean flags with structured capability requirements',
    ('MediaBuyAvailableAction', 'action'): 'core/media-buy-available-action-id.json is every legacy valid_actions string plus new structured-only action strings; kept dynamic rather than hardcoding the anyOf as a closed enum',
    # rc.3 request-only targeting input (adcp#7466): the create/update overlay must
    # distinguish omission (preserve) from an explicit `null` (clear) from a typed
    # replacement value. Tracked as its own slice in adcp-go#536 (three-state
    # HasRequiredValue sentinel encoding needs explicit maintainer sign-off before
    # implementation) — left dynamic here rather than pre-empting that design call.
    ('PackageInput', 'targeting_overlay'): 'core/targeting-input.json three-state (omit/value/null-clear) encoding has no typed Go field yet; left dynamic, and ClearField sends the null',
    ('PackageUpdate', 'targeting_overlay'): 'core/targeting-input.json three-state (omit/value/null-clear) encoding has no typed Go field yet; left dynamic, and ClearField sends the null',
    # rc.3 shared MediaBuy-level frequency_cap (adcp#7449): tracked as its own
    # slice in adcp-go#536 (typed request/response, capability readback,
    # discovery filter) — left dynamic here rather than pre-empting that work.
    ('UpdateMediaBuyRequest', 'frequency_cap'): 'root MediaBuy frequency_cap typed request/response shape is being built in adcp-go#536; left dynamic pending that slice',
    ('ListProductsExecutionReadiness', 'products'): 'each value is core/product-execution-readiness.json, whose requirements reference core/product-execution-requirement.json and core/downstream-connection-requirement.json; Product.execution_requirements stays dynamic for the same reason (SCHEMA_32_RC_ANY_FIELDS), so the two move together',
}

# AdCP 3.2 expands many existing schemas with shapes that this generator
# cannot yet represent (nested objects, unions, and composed refs). Keep the
# exact 3.2 compatibility surface explicit so adding another dynamic fallback
# still fails coverage. Proposal-negotiation fields are not in this set: those
# are fully typed above. Remove entries as generator support is added.
SCHEMA_32_RC_ANY_FIELDS = {
    ('Account', 'destination_billing_entity'),
    ('Account', 'identity_change'),
    ('Account', 'reporting_delivery_configs'),
    ('AccountWithAuthorization', 'destination_billing_entity'),
    ('AccountWithAuthorization', 'identity_change'),
    ('AccountWithAuthorization', 'reporting_delivery_configs'),
    ('BuildCreativeRequest', 'creative_representation_set'),
    ('CanonicalProduct', 'acceptance_policy_profile_ids'),
    ('CanonicalProduct', 'allowed_actions'),
    ('CanonicalProduct', 'audience_evidence'),
    ('CanonicalProduct', 'audience_evidence_selections'),
    ('CanonicalProduct', 'catalog_match'),
    ('CanonicalProduct', 'demographic_targeting'),
    ('CanonicalProduct', 'execution_requirements'),
    ('CanonicalProduct', 'forecast'),
    ('CanonicalProduct', 'format_options'),
    ('CanonicalProduct', 'list_applications'),
    ('CanonicalProduct', 'measurement_terms'),
    ('CanonicalProduct', 'overlay_support'),
    ('CanonicalProduct', 'placements'),
    ('CanonicalProduct', 'pricing_options'),
    ('CanonicalProduct', 'reporting_capabilities'),
    ('CanonicalProduct', 'targeting_resolution'),
    ('CanonicalProposal', 'commercial_terms'),
    ('CanonicalProposal', 'forecast'),
    ('CanonicalProposal', 'total_budget_guidance'),
    ('CheckGovernanceRequest', 'execution_commitment'),
    ('CheckGovernanceRequest', 'proposed_commitment'),
    ('CheckGovernanceRequest', 'runtime_attestations'),
    ('CheckGovernanceResponse', 'delivery_statement'),
    ('CheckGovernanceResponse', 'runtime_attestation_evaluations'),
    ('CreateMediaBuyRequest', 'bidding'),
    ('CreateMediaBuySuccess', 'bidding'),
    ('CreateMediaBuySuccess', 'warnings'),
    ('CreativeAsset', 'component_assets'),
    ('CreativeManifest', 'component_assets'),
    ('DeliveryReportingDimensions', 'catalog_item'),
    ('DeliveryReportingDimensions', 'creative'),
    ('DeliveryReportingDimensions', 'demographic'),
    ('DeliveryReportingDimensions', 'format'),
    ('DeliveryReportingDimensions', 'keyword'),
    ('DeliveryReportingDimensions', 'spot'),
    ('DeliveryTotals', 'ooh_metrics'),
    ('DeliveryTotals', 'time_based_views'),
    ('DeliveryTotals', 'vendor_metric_values'),
    ('DeliveryViewability', 'viewed_seconds_histogram'),
    ('DeliveryViewability', 'viewed_seconds_percentiles'),
    ('DaypartTarget', 'timezone'),
    ('DeliveryWindowPackage', 'ooh_metrics'),
    ('DeliveryWindowPackage', 'time_based_views'),
    ('DeliveryWindowPackage', 'vendor_metric_values'),
    ('GetAdcpCapabilitiesResponse', 'measurement_gateway'),
    ('GetAdcpCapabilitiesResponse', 'oauth'),
    ('GetMediaBuyDeliveryResponse', 'reporting_revision'),
    ('GetMediaBuyDeliveryResponse', 'reporting_revision_binding'),
    ('GetMediaBuyDeliveryResponse', 'reporting_rows'),
    ('GetProductsRequest', 'acceptance_context'),
    ('GetProductsRequest', 'fields'),
    ('GetProductsRequest', 'required_overlay_support'),
    ('MediaBuyDeliveryTotals', 'ooh_metrics'),
    ('MediaBuyDeliveryTotals', 'time_based_views'),
    ('MediaBuyDeliveryTotals', 'vendor_metric_values'),
    ('Package', 'audience_evidence_selections'),
    ('Package', 'bidding'),
    ('Package', 'formats_pending'),
    ('Package', 'formats_to_provide'),
    ('Package', 'targeting_resolution'),
    ('PackageAudienceDelivery', 'ooh_metrics'),
    ('PackageAudienceDelivery', 'time_based_views'),
    ('PackageAudienceDelivery', 'vendor_metric_values'),
    ('PackageCatalogItemDelivery', 'ooh_metrics'),
    ('PackageCatalogItemDelivery', 'time_based_views'),
    ('PackageCatalogItemDelivery', 'vendor_metric_values'),
    ('PackageCreativeDelivery', 'ooh_metrics'),
    ('PackageCreativeDelivery', 'time_based_views'),
    ('PackageCreativeDelivery', 'vendor_metric_values'),
    ('PackageDelivery', 'by_collection'),
    ('PackageDelivery', 'by_collection_property'),
    ('PackageDelivery', 'by_demographic'),
    ('PackageDelivery', 'by_format'),
    ('PackageDelivery', 'by_installment'),
    ('PackageDelivery', 'by_installment_property'),
    ('PackageDelivery', 'by_placement_property'),
    ('PackageDelivery', 'by_property'),
    ('PackageDelivery', 'by_spot'),
    ('PackageDelivery', 'metric_values'),
    ('PackageDelivery', 'ooh_metrics'),
    ('PackageDelivery', 'time_based_views'),
    ('PackageDelivery', 'vendor_metric_values'),
    ('PackageDevicePlatformDelivery', 'ooh_metrics'),
    ('PackageDevicePlatformDelivery', 'time_based_views'),
    ('PackageDevicePlatformDelivery', 'vendor_metric_values'),
    ('PackageDeviceTypeDelivery', 'ooh_metrics'),
    ('PackageDeviceTypeDelivery', 'time_based_views'),
    ('PackageDeviceTypeDelivery', 'vendor_metric_values'),
    ('PackageGeoDelivery', 'ooh_metrics'),
    ('PackageGeoDelivery', 'time_based_views'),
    ('PackageGeoDelivery', 'vendor_metric_values'),
    ('PackageInput', 'bidding'),
    ('PackageKeywordDelivery', 'ooh_metrics'),
    ('PackageKeywordDelivery', 'time_based_views'),
    ('PackageKeywordDelivery', 'vendor_metric_values'),
    ('PackagePlacementDelivery', 'ooh_metrics'),
    ('PackagePlacementDelivery', 'placement_identity'),
    ('PackagePlacementDelivery', 'time_based_views'),
    ('PackagePlacementDelivery', 'vendor_metric_values'),
    ('PackageUpdate', 'bidding'),
    ('Placement', 'dooh_placement_attributes'),
    ('Placement', 'identifiers'),
    ('PlanAuditEntry', 'amount'),
    ('PlanAuditEntry', 'delivery'),
    ('PlanAuditEntry', 'delivery_statement'),
    ('PlanAuditEntry', 'error'),
    ('PlanAuditEntry', 'evidence'),
    ('PlanAuditEntry', 'runtime_attestations'),
    ('PlanAuditFinding', 'details'),
    ('PlanAuditGovernedAction', 'delivery_reporting_period'),
    ('PlannedDelivery', 'bidding'),
    ('PolicyCategoryDefinition', 'facets'),
    ('PolicyEntry', 'acceptance_profile'),
    ('PolicyEntry', 'issuer'),
    ('Product', 'acceptance_policy_profile_ids'),
    ('Product', 'allowed_actions'),
    ('Product', 'audience_activation'),
    ('Product', 'audience_evidence'),
    ('Product', 'audience_evidence_selections'),
    ('Product', 'demographic_targeting'),
    ('Product', 'execution_requirements'),
    ('Product', 'list_applications'),
    ('Product', 'overlay_support'),
    ('Product', 'targeting_resolution'),
    ('ProductCardDetailed', 'reference_assets'),
    ('ProductDiscoveryCriteria', 'acceptance_context'),
    ('ProductDiscoveryCriteria', 'catalog'),
    ('ProductDiscoveryCriteria', 'outcome_target'),
    ('ProductDiscoveryCriteria', 'required_overlay_support'),
    ('ProductFilters', 'audience_activation_methods'),
    ('ProductFormatDeclaration', 'tracker_execution_contract'),
    ('ProvidePerformanceFeedbackRequest', 'evidence'),
    ('ProvidePerformanceFeedbackRequest', 'metric'),
    ('ReportPlanOutcomeError', 'details'),
    ('ReportingCapabilities', 'supports_demographic_breakdown'),
    ('RightsConstraint', 'attestation_refs'),
    ('RightsConstraint', 'disclosure'),
    ('SyncCreativesRequest', 'assignment_operations'),
    ('SyncReportingReceiptsRequest', 'adcp_major_version'),
    ('SyncReportingReceiptsResponse', 'results'),
    ('SyncReportingStatusRequest', 'adcp_major_version'),
    ('SyncReportingStatusResponse', 'results'),
    ('Targeting', 'demographics'),
    ('Targeting', 'geo_places'),
    ('Targeting', 'geo_places_exclude'),
    ('Targeting', 'placement_selection'),
    ('UpdateMediaBuyRequest', 'bidding'),
    ('UpdateMediaBuyRequest', 'total_budget'),
}

# Enum schemas
ENUM_DIR = "enums"

def safe_comment(text, max_len=80):
    """Sanitize text for embedding in a Go // comment. Strips newlines to
    prevent code injection via schema descriptions."""
    if not text:
        return ''
    sanitized = re.sub(r'\s+', ' ', text.replace('\r', ' ')).strip()
    if len(sanitized) <= max_len:
        return sanitized

    cutoff = sanitized[:max_len].rstrip()
    word_end = cutoff.rfind(' ')
    if word_end > 0:
        return cutoff[:word_end].rstrip(' ,;:-')
    return cutoff

def field_description(type_name, json_name, prop):
    """Return the preferred field description, including reviewed fallbacks."""
    override = FIELD_DESCRIPTION_OVERRIDES.get((type_name, json_name))
    if override is not None:
        return override
    desc = prop.get('description', '')
    if desc:
        return desc
    spec = FIELD_DESCRIPTION_FALLBACK_SPECS.get((type_name, json_name))
    if spec is None:
        return ''
    try:
        fallback = load_schema_spec(spec)
    except SCHEMA_RESOLUTION_ERRORS:
        return ''
    if isinstance(fallback, dict):
        return fallback.get('description', '')
    return ''

def deprecated_comment(prop):
    """Return the Go deprecation notice for a deprecated schema property."""
    if not prop.get('deprecated'):
        return ''
    desc = prop.get('description', '').replace('\n', ' ').replace('\r', '').strip()
    desc = re.sub(r'^\s*deprecated\s*:\s*', '', desc, flags=re.IGNORECASE)
    first_sentence = re.match(r'(.+?\.)(?:\s|$)', desc)
    if first_sentence:
        desc = first_sentence.group(1)
    desc = safe_comment(desc, 120)
    if desc:
        return f'Deprecated: {desc}'
    return 'Deprecated: This field is deprecated.'

def load_schema(path):
    """Load a JSON schema file, preserving property order."""
    path = Path(path)
    if not path.is_absolute():
        path = SCRIPT_DIR / path
    with open(path) as f:
        # Use object_pairs_hook to preserve key order
        return json.load(f, object_pairs_hook=OrderedDict)

def schema_exists(path):
    path = Path(path)
    if not path.is_absolute():
        path = SCRIPT_DIR / path
    return path.exists()

def json_pointer_get(doc, pointer):
    """Resolve a JSON Pointer fragment against a decoded JSON document."""
    if pointer in ('', None):
        return doc
    if not pointer.startswith('/'):
        raise ValueError(f'unsupported JSON pointer: {pointer}')
    node = doc
    for raw_part in pointer.split('/')[1:]:
        part = raw_part.replace('~1', '/').replace('~0', '~')
        if isinstance(node, list):
            node = node[int(part)]
        else:
            node = node[part]
    return node

def load_schema_spec(spec):
    """Load `path.json` or `path.json#/json/pointer` relative to schemas/."""
    path_part, _, pointer = spec.partition('#')
    schema = load_schema(path_part)
    if pointer:
        return json_pointer_get(schema, pointer)
    return schema

def resolve_ref_schema(ref):
    """Load a schema referenced by $ref. Supports bundled refs of the form
    /schemas/{version}/{path}.json and optional JSON Pointer fragments."""
    if not isinstance(ref, str):
        return None
    m = re.match(
        r'^(?:https://adcontextprotocol\.org)?/schemas/[^/]+/(.+\.json)(#.*)?$',
        ref,
    )
    if not m:
        return None
    spec = m.group(1) + (m.group(2) or '')
    path_part = spec.split('#', 1)[0]
    path = (SCRIPT_DIR / path_part).resolve()
    root = SCRIPT_DIR.resolve()
    if root != path and root not in path.parents:
        return None
    if not path.exists():
        return None
    try:
        return load_schema_spec(spec)
    except SCHEMA_RESOLUTION_ERRORS as e:
        print(f'// Warning: skipped ref {ref}: {e}', file=sys.stderr)
        return None

def ref_to_schema_path(ref):
    """Return the repo-relative schema path for a bundled local $ref."""
    if not isinstance(ref, str):
        return None
    m = re.match(
        r'^(?:https://adcontextprotocol\.org)?/schemas/[^/]+/(.+\.json)(#.*)?$',
        ref,
    )
    if not m:
        return None
    rel = m.group(1)
    path = (SCRIPT_DIR / rel).resolve()
    root = SCRIPT_DIR.resolve()
    if root != path and root not in path.parents:
        return None
    if not path.exists():
        return None
    return rel

def iter_auto_discovery_refs(schema, include_union_variants=False):
    """Yield $refs that are part of the ordinary object field graph.

    Top-level and nested oneOf/anyOf branches are deliberately skipped for
    auto-discovery. Those unions usually need explicit SDK policy (flatten,
    variant helpers, or intentional openness) instead of incidental type export.

    With include_union_variants, the top-level oneOf branches are walked: the
    generator emits them as typed variant structs (see resolve_composed_union),
    so the types their fields reference must be reachable too. Nested oneOf and
    anyOf inside a variant stay skipped.
    """
    if isinstance(schema, dict):
        ref = schema.get('$ref')
        if isinstance(ref, str):
            yield ref
        for key, value in schema.items():
            if key in ('oneOf', 'anyOf'):
                if include_union_variants and key == 'oneOf':
                    for branch in value:
                        yield from iter_auto_discovery_refs(branch)
                continue
            yield from iter_auto_discovery_refs(value)
    elif isinstance(schema, list):
        for item in schema:
            yield from iter_auto_discovery_refs(item)

def scalar_union_go_type(schema):
    """Return the element Go type for `scalar or []scalar` unions.

    This intentionally covers only the narrow wire shape used by status_filter:
    one branch is a string/enum scalar and the other is an array of that same
    scalar. More complex oneOf schemas need a discriminator-aware strategy.
    """
    if not isinstance(schema, dict):
        return None
    branches = schema.get('oneOf') or schema.get('anyOf') or []
    if len(branches) != 2:
        return None

    def branch_scalar_type(branch):
        if not isinstance(branch, dict):
            return None
        if '$ref' in branch and is_enum_ref(branch['$ref']):
            return ref_to_go_name(branch['$ref'])
        if branch.get('type') == 'string':
            return 'string'
        return None

    scalar_type = None
    array_item_type = None
    for branch in branches:
        current = branch_scalar_type(branch)
        if current:
            scalar_type = current
            continue
        if isinstance(branch, dict) and branch.get('type') == 'array':
            array_item_type = branch_scalar_type(branch.get('items', {}))

    if scalar_type and array_item_type and scalar_type == array_item_type:
        return scalar_type
    return None

def schema_accepts_empty_array(schema):
    """Report whether a scalar-or-array union permits an empty array branch."""
    if not isinstance(schema, dict):
        return True
    branches = schema.get('oneOf') or schema.get('anyOf') or []
    for branch in branches:
        if isinstance(branch, dict) and branch.get('type') == 'array':
            return int(branch.get('minItems', 0)) == 0
    return True

# Keys that give a property its own shape. A property schema with none of them
# (`{"const": "sync_creatives"}`, `{"enum": [...]}`) only narrows the values of a
# property declared elsewhere.
_SHAPE_KEYS = (
    '$ref', 'type', 'properties', 'items', 'additionalProperties',
    'allOf', 'anyOf', 'oneOf',
)

def _is_value_narrowing(prop):
    return isinstance(prop, dict) and not any(key in prop for key in _SHAPE_KEYS)

def _merge_property(props, json_name, prop):
    """Record `prop` for `json_name`, unless it only constrains a property that
    already has a shape. A oneOf branch that re-declares a shared field as
    `{"enum": [...]}`, or forbids a sibling branch's field with the boolean
    schema `false`, is a validation constraint on that field, not a new field
    type, so the declaration that gave the field its shape stays the Go type."""
    existing = props.get(json_name)
    if existing is not None:
        existing_has_shape = isinstance(existing, dict) and not _is_value_narrowing(existing)
        if existing_has_shape and (isinstance(prop, bool) or _is_value_narrowing(prop)):
            return
    props[json_name] = prop

def schema_properties(schema, _visited=None):
    """Return an ordered union of properties declared directly, through $ref,
    or through composition. allOf is flattened for generated Go structs."""
    if _visited is None:
        _visited = set()
    props = OrderedDict()
    if not isinstance(schema, dict):
        return props
    ref = schema.get('$ref')
    if ref and ref not in _visited:
        _visited.add(ref)
        ref_schema = resolve_ref_schema(ref)
        if ref_schema:
            for json_name, prop in schema_properties(ref_schema, _visited).items():
                _merge_property(props, json_name, prop)
    for key in ('allOf', 'anyOf', 'oneOf'):
        for branch in schema.get(key, []):
            for json_name, prop in schema_properties(branch, _visited).items():
                _merge_property(props, json_name, prop)
    for json_name, prop in schema.get('properties', {}).items():
        _merge_property(props, json_name, prop)
    return props

def _allof_refs(branch):
    """The `$ref`s an alternative inherits through its own `allOf`."""
    if not isinstance(branch, dict):
        return set()
    return {
        part['$ref'] for part in branch.get('allOf', [])
        if isinstance(part, dict) and isinstance(part.get('$ref'), str)
    }

# Envelope schemas a flat-union response may compose through its top-level
# allOf. 3.3.0-beta.3 adds core/protocol-envelope.json to every task response
# (adcp#8547); 3.2.2 already pairs it with core/version-envelope.json on most.
FLAT_UNION_ENVELOPE_PATHS = frozenset({
    'core/protocol-envelope.json',
    'core/version-envelope.json',
})

# Keywords that annotate a oneOf branch without constraining the instance.
_BRANCH_ANNOTATION_KEYS = frozenset({'title', 'description', '$comment', 'examples'})

# The top-level keywords flat_required_union models or can ignore: the shape's
# own, array-form `dependencies` (modelled: see flat_required_union),
# annotations, and additionalProperties (the struct drops unknown fields either
# way, as for every generated type). `x-*` extension keywords are annotations
# too. Any other keyword is a rule it does not model.
_FLAT_UNION_TOP_LEVEL_KEYS = frozenset({
    'type', 'properties', 'oneOf', 'discriminator', 'allOf', 'not',
    'additionalProperties', 'dependencies',
    '$schema', '$id', 'title', 'description', '$comment', 'examples',
    'deprecated', 'definitions', '$defs',
})

def _string_list(value):
    if isinstance(value, list) and value and all(isinstance(v, str) for v in value):
        return list(value)
    return None

def flat_required_union(schema):
    """Recognise a discriminated oneOf whose branches only switch which
    top-level properties are required or forbidden, else return None.

    The shape (list_products' `outcome: listed | unchanged`):

    - top-level `properties` declare every field, the discriminator among them
      with an `enum`;
    - `discriminator: {propertyName}` and a top-level `oneOf` of two or more
      branches;
    - each branch holds `required` (naming the discriminator), a `properties`
      that holds only the discriminator's `const`, and optionally
      `not: {required: [...]}`; nothing else but annotations;
    - the branch constants are distinct and are the discriminator's enum;
    - a top-level `allOf` may only compose the envelope schemas
      (FLAT_UNION_ENVELOPE_PATHS) by whole-file `$ref`, which add fields but no
      variants.

    The match refuses rather than skips. The top-level keys are an allowlist
    (_FLAT_UNION_TOP_LEVEL_KEYS): a keyword this function does not model
    (`dependencies`, `if`/`then`, `patternProperties`, `anyOf`, ...) is a rule
    the generated Validate would not enforce, so its presence is not the shape,
    and a bundle that adds one fails the generator loudly instead of dropping
    the rule. A top-level `not` is allowed only when every field it names is not
    a declared property, as in 3.2.2 (it forbids `proposals` and the like).

    Anything else stays on the existing paths: branches that carry properties
    of their own (list_account_changes), or nested oneOf (get_reporting_status),
    are not this shape. Go represents the match as ONE flat struct; the
    per-branch rules become a generated Validate.

    Returns {'discriminator', 'enum', 'shared_required', 'branches',
    'dependencies'}, where each branch is {'value', 'required', 'forbidden'} and
    `required` is what the branch requires beyond `shared_required`.
    `dependencies` is the array form of a top-level `dependencies`, as
    [{'key', 'required'}]: 3.3.0-beta.3's list-products-response adds
    {"collections": ["products"]}. Its fields and the key must be declared; the
    schema form is refused.
    """
    if not isinstance(schema, dict):
        return None
    branches = schema.get('oneOf')
    disc = schema.get('discriminator')
    if (
        not isinstance(branches, list) or len(branches) < 2
        or not isinstance(disc, dict)
        or not isinstance(disc.get('propertyName'), str)
    ):
        return None
    if any(
        key not in _FLAT_UNION_TOP_LEVEL_KEYS and not key.startswith('x-')
        for key in schema
    ):
        return None
    if schema.get('type', 'object') != 'object':
        return None
    name = disc['propertyName']
    props = schema.get('properties')
    if not isinstance(props, dict) or not isinstance(props.get(name), dict):
        return None
    enum = props[name].get('enum')
    if not isinstance(enum, list) or not all(isinstance(v, str) for v in enum):
        return None

    if 'not' in schema and not _top_level_not_forbids_only_undeclared(schema['not'], props):
        return None

    dependencies = []
    raw_dependencies = schema.get('dependencies', {})
    if not isinstance(raw_dependencies, dict):
        return None
    for key, dependents in raw_dependencies.items():
        # Array form only: "if key is present, these are required". The schema
        # form (an object value) is a rule this does not model.
        dependents = _string_list(dependents)
        if key not in props or dependents is None or any(d not in props for d in dependents):
            return None
        dependencies.append({'key': key, 'required': dependents})

    all_of = schema.get('allOf', [])
    if not isinstance(all_of, list):
        return None
    for item in all_of:
        if not isinstance(item, dict) or set(item) != {'$ref'}:
            return None
        ref = item['$ref']
        if not isinstance(ref, str) or '#' in ref:
            return None
        if ref_to_schema_path(ref) not in FLAT_UNION_ENVELOPE_PATHS:
            return None

    parsed = []
    for branch in branches:
        if not isinstance(branch, dict):
            return None
        if not set(branch) <= {'required', 'properties', 'not'} | _BRANCH_ANNOTATION_KEYS:
            return None
        required = _string_list(branch.get('required'))
        branch_props = branch.get('properties')
        if required is None or name not in required:
            return None
        if (
            not isinstance(branch_props, dict) or set(branch_props) != {name}
            or not isinstance(branch_props[name], dict)
            or not isinstance(branch_props[name].get('const'), str)
        ):
            return None
        forbidden = []
        if 'not' in branch:
            negation = branch['not']
            if not isinstance(negation, dict) or set(negation) != {'required'}:
                return None
            forbidden = _string_list(negation['required'])
            if forbidden is None:
                return None
        if any(field not in props for field in required + forbidden):
            return None
        parsed.append({
            'value': branch_props[name]['const'],
            'required': required,
            'forbidden': forbidden,
        })

    values = [b['value'] for b in parsed]
    if len(set(values)) != len(values) or set(values) != set(enum):
        return None

    shared = [
        field for field in parsed[0]['required']
        if all(field in b['required'] for b in parsed)
    ]
    for b in parsed:
        b['required'] = [f for f in b['required'] if f not in shared]
    return {
        'discriminator': name,
        'enum': list(enum),
        'shared_required': shared,
        'branches': parsed,
        'dependencies': dependencies,
    }

def _top_level_not_forbids_only_undeclared(negation, props):
    """True when a top-level `not` only forbids fields the schema does not
    declare: `{required: [a]}` or `{anyOf: [{required: [a]}, ...]}`. Such a
    rule has no Go field to check, so the struct needs nothing for it."""
    if not isinstance(negation, dict):
        return False
    if set(negation) == {'required'}:
        groups = [negation]
    elif set(negation) == {'anyOf'} and isinstance(negation['anyOf'], list):
        groups = negation['anyOf']
    else:
        return False
    for group in groups:
        if not isinstance(group, dict) or set(group) != {'required'}:
            return False
        names = _string_list(group['required'])
        if names is None or any(n in props for n in names):
            return False
    return True

def flat_union_conditional_fields(spec):
    """JSON names whose presence matters to a flat union's Validate beyond the
    shared required set: what some branches require or forbid, and the keys and
    dependents of `dependencies`."""
    names = []
    for branch in spec['branches']:
        for json_name in branch['required'] + branch['forbidden']:
            if json_name not in names:
                names.append(json_name)
    for dependency in spec['dependencies']:
        for json_name in [dependency['key']] + dependency['required']:
            if json_name not in names:
                names.append(json_name)
    return names

def _is_tool_response_object(schema):
    """True for a schema loaded from a TOOL_SCHEMAS response, matched by its
    `$id`. The flat-union rule belongs to those: the enum and the Validate it
    needs are emitted only for them (tool_flat_union), so the required set
    (schema_required_names) must follow the same gate."""
    sid = schema.get('$id') if isinstance(schema, dict) else None
    return isinstance(sid, str) and any(
        is_tool_response_schema(path) and sid.endswith('/' + path)
        for path in TOOL_SCHEMAS
    )

def schema_required_names(schema, _visited=None):
    """Return fields required by the schema. For generation, allOf-required
    fields are required; anyOf/oneOf branch requirements are intentionally not
    merged because only one branch applies. The exception is a base every
    branch extends through `allOf: [{"$ref": base}]`: whichever branch applies,
    the base's required fields apply with it."""
    if _visited is None:
        _visited = set()
    required = set()
    if not isinstance(schema, dict):
        return required
    ref = schema.get('$ref')
    if ref and ref not in _visited:
        _visited.add(ref)
        ref_schema = resolve_ref_schema(ref)
        if ref_schema:
            required.update(schema_required_names(ref_schema, _visited))
    required.update(schema.get('required', []))
    flat = flat_required_union(schema)
    if flat and _is_tool_response_object(schema):
        # Every branch of a flat union requires these, so the struct does too.
        required.update(flat['shared_required'])
    for branch in schema.get('allOf', []):
        required.update(schema_required_names(branch, _visited))
    for key in ('oneOf', 'anyOf'):
        branches = schema.get(key)
        if not branches:
            continue
        shared_bases = set.intersection(*(_allof_refs(branch) for branch in branches))
        for base in sorted(shared_bases):
            base_schema = resolve_ref_schema(base)
            if base_schema:
                required.update(schema_required_names(base_schema, set(_visited)))
    return required

def has_struct_fields(schema):
    """True when a schema can emit a Go struct. This includes top-level oneOf
    schemas whose branches declare object properties; Go represents those as a
    flattened struct with the union of variant fields, matching the hand-written
    oneOf pattern used elsewhere in this package."""
    return bool(schema_properties(schema))

def can_auto_generate_ref_schema(schema):
    """True when an otherwise unlisted $ref target is safe to emit as a struct.

    Auto-discovery is intentionally narrower than the hand-curated schema lists:
    it picks up plain object schemas and object allOf compositions, but leaves
    top-level anyOf/oneOf union payloads alone. Broad union payloads often need
    custom Go ergonomics or intentionally remain open extension points.
    """
    if not isinstance(schema, dict):
        return False
    if schema.get('type') == 'object' or 'properties' in schema or 'allOf' in schema:
        return has_struct_fields(schema)
    if 'oneOf' in schema and schema.get('discriminator'):
        branches = schema.get('oneOf', [])
        if branches and all(isinstance(branch, dict) for branch in branches):
            return has_struct_fields(schema)
    return False

def ref_to_go_name(ref):
    """Convert a $ref path to a Go type name.
    /schemas/core/product.json -> Product
    /schemas/enums/delivery-type.json -> DeliveryType (string)
    """
    # Strip /schemas/ prefix and .json suffix
    ref = ref.replace("/schemas/", "").replace(".json", "")
    parts = ref.split("/")
    name = parts[-1]  # e.g., "delivery-type" or "product"
    return pascal_case(name)

def pascal_case(s):
    """Convert kebab-case or snake_case to PascalCase. Fully capitalizes
    known acronyms (e.g. 'id' -> 'ID') and their trivial plurals (e.g.
    'ids' -> 'IDs'), which matters for Go idioms like FormatIDs, PropertyIDs."""
    parts = re.split(r'[-_]', s)
    result = []
    acronyms = {'id', 'url', 'uri', 'api', 'http', 'html', 'css', 'json', 'xml', 'uid', 'ip', 'rid', 'cpm', 'cpc', 'cpa', 'cta', 'mcp', 'ai', 'c2pa'}
    for p in parts:
        lp = p.lower()
        if lp in acronyms:
            result.append(p.upper())
        elif len(lp) > 1 and lp.endswith('s') and lp[:-1] in acronyms:
            result.append(p[:-1].upper() + 's')
        else:
            result.append(p[0].upper() + p[1:] if p else '')
    return ''.join(result)

def is_enum_ref(ref):
    """Check if a $ref points to an enum schema."""
    return '/enums/' in ref


_WILL_GENERATE_CACHE = None
_AUTO_REF_SCHEMA_CACHE = None
_REQUEST_REACH_CACHE = None  # (key, (requested, answered)); see request_reach

def _reset_will_generate_cache():
    """Clear the cache so the next `_will_generate_set()` call rebuilds from
    current CORE_SCHEMAS/TOOL_SCHEMAS/WEBHOOK_SCHEMAS. Called at the top of
    `generate()` to guarantee correctness when the module is used across
    multiple runs (e.g. imported by lint.py then invoked standalone)."""
    global _WILL_GENERATE_CACHE, _AUTO_REF_SCHEMA_CACHE, _SCALAR_ALIAS_NAMES_CACHE
    global _FLAT_UNION_TYPES_CACHE
    _FLAT_UNION_TYPES_CACHE = None
    _WILL_GENERATE_CACHE = None
    _AUTO_REF_SCHEMA_CACHE = None
    _SCALAR_ALIAS_NAMES_CACHE = None


def _schema_spec_path(spec):
    """Return the filesystem schema path portion from path.json[#/pointer]."""
    return spec.split('#', 1)[0]


def _generation_seed_schema_paths():
    """Schema files whose refs define the generator's reachable type graph."""
    paths = []
    seen = set()
    for rel in CORE_SCHEMAS + SUPPORT_SCHEMAS + TOOL_SCHEMAS + WEBHOOK_SCHEMAS:
        if rel not in seen:
            paths.append(rel)
            seen.add(rel)
    for spec in INLINE_SCHEMA_TYPES.values():
        rel = _schema_spec_path(spec)
        if rel not in seen:
            paths.append(rel)
            seen.add(rel)
    for specs in UNION_SCHEMA_TYPES.values():
        if isinstance(specs, str):
            specs = (specs,)
        for spec in specs:
            rel = _schema_spec_path(spec)
            if rel not in seen:
                paths.append(rel)
                seen.add(rel)
    return paths


def _schema_type_name(path):
    return REF_ALIASES.get(pascal_case(Path(path).stem), pascal_case(Path(path).stem))


def _explicit_generated_type_names():
    """Names generated without auto-ref discovery."""
    names = set(KNOWN_TYPES)
    for rel in CORE_SCHEMAS + SUPPORT_SCHEMAS:
        if schema_exists(rel):
            names.add(_schema_type_name(rel))
    for rel in TOOL_SCHEMAS + WEBHOOK_SCHEMAS:
        if schema_exists(rel):
            names.add(pascal_case(Path(rel).stem))
    names.update(INLINE_SCHEMA_TYPES.keys())
    names.update(supported_union_schemas(skip_names=KNOWN_TYPES).keys())
    names.update(_schema_type_name(rel) for rel in composed_union_target_paths())
    return names


def schema_has_unreviewed_any(type_name, schema):
    """Return True when emitting this struct would add unreviewed dynamic any."""
    props = schema_properties(schema)
    required_set = schema_required_names(schema)
    for json_name, prop in props.items():
        if not isinstance(prop, dict):
            continue
        go_type, reason = field_go_type_info(type_name, json_name, prop, required_set)
        if not contains_dynamic_any(go_type):
            continue
        if any_allowance(type_name, json_name, go_type, reason) is None:
            return True
    return False


def auto_ref_schema_paths():
    """Return unlisted local object schemas reachable by $ref from generated roots.

    This lets new protocol object types become Go structs without requiring a
    hand edit to CORE_SCHEMAS for every additive schema file. The result is
    stable-sorted for deterministic generated output.
    """
    global _AUTO_REF_SCHEMA_CACHE
    if _AUTO_REF_SCHEMA_CACHE is not None:
        return _AUTO_REF_SCHEMA_CACHE

    union_targets = composed_union_target_paths()
    configured = set(_generation_seed_schema_paths()) | union_targets
    discovered = set()
    queued = list(_generation_seed_schema_paths())
    visited = set()

    while queued:
        rel = queued.pop(0)
        if rel in visited or not schema_exists(rel):
            continue
        visited.add(rel)
        try:
            schema = load_schema(rel)
        except SCHEMA_RESOLUTION_ERRORS as e:
            print(f'// Warning: skipped schema {rel}: {e}', file=sys.stderr)
            continue

        for ref in iter_auto_discovery_refs(
            schema, include_union_variants=rel in union_targets,
        ):
            ref_path = ref_to_schema_path(ref)
            if not ref_path or ref_path in visited:
                continue
            if not schema_exists(ref_path):
                continue
            try:
                ref_schema = load_schema(ref_path)
            except SCHEMA_RESOLUTION_ERRORS as e:
                print(f'// Warning: skipped schema {ref_path}: {e}', file=sys.stderr)
                continue

            if ref_path not in queued:
                queued.append(ref_path)
            if ref_path not in configured and can_auto_generate_ref_schema(ref_schema):
                discovered.add(ref_path)

    explicit_names = _explicit_generated_type_names()
    paths_by_name = {}
    for path in discovered:
        paths_by_name.setdefault(_schema_type_name(path), []).append(path)
    collisions = {
        name: sorted(paths)
        for name, paths in paths_by_name.items()
        if len(paths) > 1 or (name in explicit_names and name not in KNOWN_TYPES)
    }
    if collisions:
        details = '; '.join(
            f'{name}: {", ".join(paths)}'
            for name, paths in sorted(collisions.items())
        )
        raise ValueError(
            'auto-discovered schema type name collision; add REF_ALIASES or '
            f'promote one schema explicitly: {details}'
        )

    # Filter out schemas that would add new unreviewed `any` fallbacks. Use a
    # fixed point so a kept candidate cannot type-reference another candidate
    # that is later filtered out.
    remaining = set(discovered)
    global _WILL_GENERATE_CACHE
    previous_will_generate_cache = _WILL_GENERATE_CACHE
    try:
        while True:
            _WILL_GENERATE_CACHE = explicit_names | {
                _schema_type_name(path) for path in remaining
            }
            filtered = []
            for path in sorted(remaining):
                name = _schema_type_name(path)
                # Explicit hand-written names are valid discovery leaves, but
                # are not emitted again in the auto-ref section.
                if name in explicit_names:
                    continue
                try:
                    schema = load_schema(path)
                except SCHEMA_RESOLUTION_ERRORS as e:
                    print(f'// Warning: skipped schema {path}: {e}', file=sys.stderr)
                    continue
                if schema_has_unreviewed_any(name, schema):
                    continue
                filtered.append(path)
            filtered_set = set(filtered)
            if filtered_set == {
                path for path in remaining
                if _schema_type_name(path) not in explicit_names
            }:
                break
            remaining = filtered_set
        filtered = sorted(remaining)
        filtered = [
            path for path in filtered
            if _schema_type_name(path) not in explicit_names
        ]
    finally:
        _WILL_GENERATE_CACHE = previous_will_generate_cache

    _AUTO_REF_SCHEMA_CACHE = tuple(filtered)
    return _AUTO_REF_SCHEMA_CACHE


def _will_generate_set():
    """Names (after REF_ALIASES) that this generator run will emit.
    Used so `resolve_go_type` can typed-reference a schema-derived type even
    though it hasn't been emitted yet at the moment of the first reference.
    Excludes schemas that will not produce a struct. Core/support oneOf schemas
    with object branches are included because generation flattens their variant
    fields into one struct; top-level tool response oneOf schemas are included
    because generation emits a closed interface plus concrete variants."""
    global _WILL_GENERATE_CACHE
    if _WILL_GENERATE_CACHE is not None:
        return _WILL_GENERATE_CACHE
    names = set()
    for rel in CORE_SCHEMAS + SUPPORT_SCHEMAS + list(auto_ref_schema_paths()):
        if not schema_exists(rel):
            continue
        try:
            schema = load_schema(rel)
        except SCHEMA_RESOLUTION_ERRORS as e:
            print(f'// Warning: skipped schema {rel}: {e}', file=sys.stderr)
            continue
        if has_struct_fields(schema):
            stem = Path(rel).stem
            name = REF_ALIASES.get(pascal_case(stem), pascal_case(stem))
            names.add(name)
    for rel in TOOL_SCHEMAS + WEBHOOK_SCHEMAS:
        if not schema_exists(rel):
            continue
        try:
            schema = load_schema(rel)
        except SCHEMA_RESOLUTION_ERRORS as e:
            print(f'// Warning: skipped schema {rel}: {e}', file=sys.stderr)
            continue
        if schema.get('type') == 'object' and 'properties' in schema:
            stem = Path(rel).stem
            name = REF_ALIASES.get(pascal_case(stem), pascal_case(stem))
            names.add(name)
        elif 'oneOf' in schema and is_tool_response_schema(rel):
            stem = Path(rel).stem
            name = REF_ALIASES.get(pascal_case(stem), pascal_case(stem))
            names.add(name)
        else:
            composition = tool_union_composition(rel, schema)
            if composition:
                stem = Path(rel).stem
                names.add(REF_ALIASES.get(pascal_case(stem), pascal_case(stem)))
                names.add(composition[0])
    for name, spec in INLINE_SCHEMA_TYPES.items():
        try:
            schema = load_schema_spec(spec)
        except SCHEMA_RESOLUTION_ERRORS as e:
            print(f'// Warning: skipped {name} ({spec}: {e})', file=sys.stderr)
            continue
        if schema_properties(schema):
            names.add(name)
    for name in supported_union_schemas(skip_names=KNOWN_TYPES):
        names.add(name)
    _WILL_GENERATE_CACHE = names
    return names

def resolve_allof_go_type_info(branches, required=False):
    """Resolve allOf when the composition has a lossless Go field type.

    The common schema pattern is `$ref` plus validation-only constraints (for
    example `not.required`). In that case the SDK field can use the referenced
    Go type without inventing a second wrapper type. Compositions that add
    inline properties still fall back to `any` unless they are explicitly named
    through INLINE_SCHEMA_TYPES/INLINE_TYPE_HINTS.
    """
    if len(branches) == 1 and isinstance(branches[0], dict):
        return resolve_go_type_info(branches[0], required)

    ref_types = []
    ref_property_names = set()
    structural_branches = []
    for branch in branches:
        if not isinstance(branch, dict):
            return 'any', 'unsupported_allOf'
        if '$ref' in branch:
            branch_extra = {
                key: value for key, value in branch.items()
                if key not in ('$ref', 'description', 'title')
            }
            if schema_properties(branch_extra):
                return 'any', 'unsupported_allOf'
            go_type, reason = resolve_go_type_info(branch, required)
            if reason:
                return 'any', f'allOf_ref:{reason}'
            ref_types.append(go_type)
            ref_schema = resolve_ref_schema(branch['$ref'])
            if ref_schema:
                ref_property_names.update(schema_properties(ref_schema).keys())
            continue
        if schema_properties(branch):
            structural_branches.append(branch)

    if len(ref_types) == 1 and not structural_branches:
        return ref_types[0], None

    if len(ref_types) == 1 and structural_branches:
        validation_only = True
        for branch in structural_branches:
            branch_props = set(schema_properties(branch).keys())
            if not branch_props:
                continue
            if not branch_props.issubset(ref_property_names):
                validation_only = False
                break
        if validation_only:
            return ref_types[0], None

    if not ref_types and len(structural_branches) == 1:
        return resolve_go_type_info(structural_branches[0], required)

    return 'any', 'unsupported_allOf'

_SCALAR_ALIAS_NAMES_CACHE = None

def scalar_alias_go_names():
    """Go names that are scalar aliases: every enum type (`type X = string`) and
    the scalar Go types a $ref can be aliased to."""
    global _SCALAR_ALIAS_NAMES_CACHE
    if _SCALAR_ALIAS_NAMES_CACHE is None:
        names = {'string', 'int', 'float64', 'bool'}
        enum_dir = SCRIPT_DIR / ENUM_DIR
        if enum_dir.exists():
            for f in sorted(enum_dir.iterdir()):
                if f.suffix != '.json':
                    continue
                with open(f) as fh:
                    if json.load(fh).get('enum'):
                        names.add(pascal_case(f.stem))
        names.update(INLINE_ENUM_TYPES)
        _SCALAR_ALIAS_NAMES_CACHE = names
    return _SCALAR_ALIAS_NAMES_CACHE

def is_object_schema(schema):
    """True for a schema that describes a JSON object: `type: object`,
    `properties`, or fields declared through composition."""
    return isinstance(schema, dict) and (
        schema.get('type') == 'object'
        or 'properties' in schema
        or has_struct_fields(schema)
    )

def field_bound_refs(prop):
    """`$ref`s whose Go type a struct field is typed with (see resolve_go_type_info)."""
    if not isinstance(prop, dict):
        return
    ref = prop.get('$ref')
    if isinstance(ref, str):
        yield ref
    if isinstance(prop.get('items'), dict):
        yield from field_bound_refs(prop['items'])
    if isinstance(prop.get('additionalProperties'), dict):
        yield from field_bound_refs(prop['additionalProperties'])
    for branch in prop.get('allOf', []):
        yield from field_bound_refs(branch)

def object_ref_scalar_alias_violations(type_name, schema):
    """Fields of `schema` whose `$ref` to an object schema would be typed as a
    string, number or bool alias.

    Two protocol files can PascalCase to one Go name, and a name in KNOWN_TYPES
    is trusted. `core/canonical-media-buy-action.json` (an object) and
    `enums/canonical-media-buy-action.json` (a string enum) both gave
    `CanonicalMediaBuyAction`, so an array of the objects became `[]string`.
    """
    scalar_names = scalar_alias_go_names()
    violations = []
    for json_name, prop in schema_properties(schema).items():
        if not isinstance(prop, dict) or (type_name, json_name) in INLINE_TYPE_HINTS:
            continue
        for ref in field_bound_refs(prop):
            if is_enum_ref(ref):
                continue
            ref_schema = resolve_ref_schema(ref)
            if not is_object_schema(ref_schema):
                continue
            name = ref_to_go_name(ref)
            name = REF_ALIASES.get(name, name)
            if name in scalar_names:
                violations.append({
                    'type': type_name,
                    'json': json_name,
                    'ref': ref,
                    'go_type': name,
                })
    return violations

def format_object_ref_scalar_alias_violation(violation):
    return (
        f'{violation["type"]}.{violation["json"]} references {violation["ref"]}, '
        f'an object schema, but its Go type {violation["go_type"]} is a scalar '
        'alias (an enum or a scalar type). Give the object its own Go name with '
        'a REF_ALIASES entry, and drop its name from KNOWN_TYPES.'
    )

_OBJECT_REF_ALIAS_VIOLATIONS = []

def raise_on_object_ref_scalar_alias_violations():
    violations = list(_OBJECT_REF_ALIAS_VIOLATIONS)
    del _OBJECT_REF_ALIAS_VIOLATIONS[:]
    if violations:
        raise ValueError(
            'object $ref bound to a scalar Go type:\n  '
            + '\n  '.join(format_object_ref_scalar_alias_violation(v) for v in violations)
        )

def resolve_go_type_info(prop, required=False):
    """Resolve a JSON schema property to a Go type string and fallback reason.

    The reason is None when the type is fully represented. When the generated Go
    type contains `any`, the reason explains why the generator fell back.
    """
    if '$ref' in prop:
        ref = prop['$ref']
        if is_enum_ref(ref):
            return ref_to_go_name(ref), None
        ref_schema = resolve_ref_schema(ref)
        if isinstance(ref_schema, dict) and ref_schema.get('type') == 'string':
            return 'string', None
        name = ref_to_go_name(ref)
        # Error conflicts with the Error function in errors.go
        if name == 'Error':
            return 'AdcpError', 'adcp_error_alias'
        # Apply aliases for schema names that don't match Go type names
        name = REF_ALIASES.get(name, name)
        if name in ('string', 'int', 'float64', 'bool', 'any'):
            reason = 'ref_alias_any' if name == 'any' else None
            return name, reason
        # Resolve if the type is hand-written (KNOWN_TYPES) or will be
        # emitted from one of the registered schema lists in this run.
        if name in KNOWN_TYPES or name in _will_generate_set():
            return name, None
        return 'any', f'unknown_ref:{ref}'  # Avoid undefined type errors

    if 'allOf' in prop:
        return resolve_allof_go_type_info(prop.get('allOf', []), required)

    typ = prop.get('type', '')
    if isinstance(typ, list):
        non_null_types = [t for t in typ if t != 'null']
        if len(non_null_types) == 1:
            nested = dict(prop)
            nested['type'] = non_null_types[0]
            go_type, reason = resolve_go_type_info(nested, required)
            if not (
                go_type.startswith('*') or
                go_type.startswith('[]') or
                go_type.startswith('map[')
            ):
                go_type = f'*{go_type}'
            return go_type, reason
        return 'any', 'union'

    if typ == 'string':
        return 'string', None
    elif typ == 'integer':
        return 'int', None
    elif typ == 'number':
        return 'float64', None
    elif typ == 'boolean':
        return 'bool', None
    elif typ == 'array':
        items = prop.get('items', {})
        if isinstance(items, dict):
            item_type, reason = resolve_go_type_info(items)
            return f'[]{item_type}', f'array_item:{reason}' if reason else None
        return '[]any', 'array_missing_items'
    elif typ == 'object':
        # Check for additionalProperties (map type)
        addl = prop.get('additionalProperties')
        if isinstance(addl, dict) and addl:
            val_type, reason = resolve_go_type_info(addl)
            return f'map[string]{val_type}', f'map_value:{reason}' if reason else None
        # Check if it has properties (structured object)
        if 'properties' in prop:
            return 'any', 'inline_object'
        return 'map[string]any', 'freeform_object'
    elif 'oneOf' in prop or 'anyOf' in prop:
        return 'any', 'union'
    elif 'const' in prop:
        return 'string', None
    else:
        return 'any', 'unspecified_schema_type'


def resolve_go_type(prop, required=False):
    """Resolve a JSON schema property to a Go type string."""
    go_type, _ = resolve_go_type_info(prop, required)
    return go_type


def is_any_type(go_type):
    """True if a generated type string includes Go's dynamic `any`."""
    return (
        go_type == 'any' or
        go_type == '[]any' or
        go_type == 'map[string]any' or
        go_type.endswith(']any') or
        '[]any' in go_type
    )


def contains_dynamic_any(go_type):
    """True if a generated type uses any directly or through an alias."""
    return is_any_type(go_type) or 'AdcpError' in go_type


# --- Request fields that accept null: NullFields -----------------------------
#
# A request property with a null branch (`type: [.., "null"]`, a null
# anyOf/oneOf branch, a null enum value or const) means three things on the wire:
# omitted (keep what is stored), null (what the field's schema says: remove it,
# restore a default, or clear it) and a value (replace it). A pointer or `any`
# field cannot send the second state without a sentinel, and decoding turns it
# back into omission. A struct that only requests reach gets a `NullFields
# []string` list for these properties (see adcp/v3/sendfields.go): the generator
# emits the list and a MarshalJSON, and the field's Go type does not change.
# The list is for sending only; decoding does not fill it. A struct that a
# response or webhook also reaches is left alone, since its fields decode
# responses, where a pointer is the right shape.

def _is_null_schema(schema):
    """True for a schema that only allows null."""
    return isinstance(schema, dict) and (
        schema.get('type') == 'null'
        or ('const' in schema and schema['const'] is None)
    )


def schema_has_null_branch(prop, _seen=None):
    """True when `prop` accepts null, after $ref resolution: `type` lists
    "null", an anyOf/oneOf branch is (or itself accepts) null, or `enum` or
    `const` allows null. Only the property's own shape counts, not the
    properties of an object it describes."""
    if not isinstance(prop, dict):
        return False
    seen = set() if _seen is None else _seen
    ref = prop.get('$ref')
    if isinstance(ref, str):
        if ref in seen:
            return False
        seen.add(ref)
        if schema_has_null_branch(resolve_ref_schema(ref), seen):
            return True
    typ = prop.get('type')
    if isinstance(typ, list) and 'null' in typ:
        return True
    if 'const' in prop and prop['const'] is None:
        return True
    enum = prop.get('enum')
    if isinstance(enum, list) and None in enum:
        return True
    for key in ('anyOf', 'oneOf'):
        branches = prop.get(key)
        if not isinstance(branches, list):
            continue
        for branch in branches:
            if _is_null_schema(branch) or schema_has_null_branch(branch, seen):
                return True
    all_of = prop.get('allOf')
    if isinstance(all_of, list) and len(all_of) == 1:
        return schema_has_null_branch(all_of[0], seen)
    return False


def _iter_all_refs(node):
    """Yield every $ref under `node`, whatever its position. $defs and
    definitions are not entered: a $ref that names one brings it in."""
    if isinstance(node, dict):
        ref = node.get('$ref')
        if isinstance(ref, str):
            yield ref
        for key, value in node.items():
            if key in ('$defs', 'definitions'):
                continue
            yield from _iter_all_refs(value)
    elif isinstance(node, list):
        for item in node:
            yield from _iter_all_refs(item)


def _normalize_spec(path, pointer=''):
    return f'{path}#{pointer}' if pointer else path


def _spec_is_covered(visited, spec):
    """True when `spec` is a node of the schema, or inside a node, in `visited`."""
    path, _, pointer = spec.partition('#')
    if path in visited:
        return True
    if not pointer:
        return False
    parts = pointer.split('/')
    return any(
        _normalize_spec(path, '/'.join(parts[:i])) in visited
        for i in range(2, len(parts) + 1)
    )


def _reachable_specs(root_specs):
    """Schema nodes (`path.json` or `path.json#/pointer`) reachable by $ref
    from `root_specs`, the roots included. Each node is walked whole, through
    every union branch."""
    visited = set()
    queue = list(root_specs)
    while queue:
        spec = queue.pop()
        if spec in visited:
            continue
        visited.add(spec)
        try:
            node = load_schema_spec(spec)
        except SCHEMA_RESOLUTION_ERRORS:
            continue
        path = spec.split('#', 1)[0]
        for ref in _iter_all_refs(node):
            fragment = ref.partition('#')[2]
            if ref.startswith('#'):
                target_path = path
            else:
                target_path = ref_to_schema_path(ref)
            if not target_path:
                continue
            queue.append(_normalize_spec(target_path, fragment))
    return visited


def _specs_by_struct_name():
    """Every schema node each Go struct name is derived from, hand-written
    structs included. A name can have several: an alias that merges two
    schemas, or an inline type reused for sibling pointers."""
    specs = {}

    def add(name, spec):
        specs.setdefault(name, set()).add(spec)

    # Union variants of a tool response are not listed: nothing requests them.
    for rel in (
        CORE_SCHEMAS + SUPPORT_SCHEMAS + list(auto_ref_schema_paths())
        + TOOL_SCHEMAS + WEBHOOK_SCHEMAS
    ):
        add(_schema_type_name(rel), rel)
    for name, spec in INLINE_SCHEMA_TYPES.items():
        add(name, spec)
    for name, spec in HAND_WRITTEN_SCHEMA_SPECS.items():
        add(name, spec)
    for table in (HAND_WRITTEN_INLINE_SCHEMA_SPECS, SHARED_INLINE_OVERRIDES):
        for name, pointers in table.items():
            for spec in pointers:
                add(name, spec)
    return specs


def _struct_names_reached(root_specs, specs_by_name):
    """Go struct names whose schema a walk from `root_specs` reaches. A struct
    that INLINE_TYPE_HINTS names for a field of a reached struct is reached
    too: the hint reuses a Go type that its own schema pointer does not show."""
    roots = set(root_specs)
    while True:
        visited = _reachable_specs(roots)
        names = {
            name for name, specs in specs_by_name.items()
            if any(_spec_is_covered(visited, spec) for spec in specs)
        }
        added = False
        for (type_name, _), hint in INLINE_TYPE_HINTS.items():
            if type_name not in names:
                continue
            for ident in re.findall(r'[A-Za-z_]\w*', hint):
                if ident in specs_by_name and ident not in names:
                    names.add(ident)
                    new_roots = specs_by_name[ident] - roots
                    if new_roots:
                        roots |= new_roots
                        added = True
        if not added:
            return names


def _request_reach_key():
    """Everything request_reach() reads. The reach is expensive (it walks every
    schema the tools reach) and the tables do not change while a run generates,
    so it is kept until one of them does."""
    return (
        schema_exists, load_schema, ref_to_schema_path, resolve_ref_schema,
        repr((
            CORE_SCHEMAS, SUPPORT_SCHEMAS, TOOL_SCHEMAS, WEBHOOK_SCHEMAS,
            INLINE_SCHEMA_TYPES, sorted(KNOWN_TYPES), INLINE_TYPE_HINTS,
            REF_ALIASES, HAND_WRITTEN_SCHEMA_SPECS, HAND_WRITTEN_INLINE_SCHEMA_SPECS,
            SHARED_INLINE_OVERRIDES, UNION_SCHEMA_TYPES,
        )),
    )


def request_reach():
    """(requested, answered): the Go struct names a `*-request.json` tool
    schema reaches, and the names a tool response or webhook schema reaches."""
    global _REQUEST_REACH_CACHE
    key = _request_reach_key()
    if _REQUEST_REACH_CACHE is not None and _REQUEST_REACH_CACHE[0] == key:
        return _REQUEST_REACH_CACHE[1]
    existing = [rel for rel in TOOL_SCHEMAS if schema_exists(rel)]
    request_roots = [rel for rel in existing if Path(rel).stem.endswith('-request')]
    response_roots = [rel for rel in existing if Path(rel).stem.endswith('-response')]
    response_roots += [rel for rel in WEBHOOK_SCHEMAS if schema_exists(rel)]
    specs_by_name = _specs_by_struct_name()
    reach = (
        frozenset(_struct_names_reached(request_roots, specs_by_name)),
        frozenset(_struct_names_reached(response_roots, specs_by_name)),
    )
    _REQUEST_REACH_CACHE = (key, reach)
    return reach


def request_only_struct_names():
    """Go struct names that a `*-request.json` tool schema reaches and no
    tool response or webhook schema reaches. Only these get a NullFields list."""
    requested, answered = request_reach()
    return requested - answered


_LEGACY_VALUE_NUMBERS = None

def legacy_value_numbers():
    """{(Go type, json name)} of the optional number fields that adcp/v3 already
    generated as plain values before AdCP 3.3 (legacy_value_numbers.txt). Their
    type stays: changing it breaks callers. Every other optional number the
    schema lets be zero is generated as a pointer."""
    global _LEGACY_VALUE_NUMBERS
    if _LEGACY_VALUE_NUMBERS is None:
        text = (SCRIPT_DIR / 'legacy_value_numbers.txt').read_text()
        _LEGACY_VALUE_NUMBERS = frozenset(
            tuple(line.split('.', 1)) for line in text.split() if line
        )
    return _LEGACY_VALUE_NUMBERS

def schema_allows_zero(prop):
    """False when a number schema cannot be satisfied by 0."""
    if not isinstance(prop, dict):
        return True
    low, high = prop.get('minimum'), prop.get('maximum')
    ex_low, ex_high = prop.get('exclusiveMinimum'), prop.get('exclusiveMaximum')
    if isinstance(low, (int, float)) and low > 0:
        return False
    if isinstance(high, (int, float)) and high < 0:
        return False
    if isinstance(ex_low, (int, float)) and not isinstance(ex_low, bool) and ex_low >= 0:
        return False
    if isinstance(ex_high, (int, float)) and not isinstance(ex_high, bool) and ex_high <= 0:
        return False
    if 'const' in prop and prop['const'] != 0:
        return False
    if isinstance(prop.get('enum'), list) and 0 not in prop['enum']:
        return False
    return True

def should_pointer_optional_type(go_type):
    """True when an optional zero-value field needs a pointer to omit cleanly."""
    if go_type.startswith('*') or go_type.startswith('[]') or go_type.startswith('map['):
        return False
    if go_type in ('string', 'int', 'float64', 'bool', 'any', 'AdcpError'):
        return False
    return True


def tool_flat_union(path, schema):
    """The flat_required_union spec of a tool response schema, else None.
    Only responses qualify: a request has no oneOf to flatten (see
    validate_top_level_tool_union)."""
    if not is_tool_response_schema(path) or not _is_tool_response_object(schema):
        return None
    return flat_required_union(schema)

def flat_union_tool_responses():
    """`(Go name, path, schema, spec)` for each TOOL_SCHEMAS response that is a
    flat required-only union, in TOOL_SCHEMAS order."""
    found = []
    for path in TOOL_SCHEMAS:
        if not schema_exists(path):
            continue
        schema = load_schema(path)
        spec = tool_flat_union(path, schema)
        if spec:
            stem = Path(path).stem
            found.append((REF_ALIASES.get(pascal_case(stem), pascal_case(stem)), path, schema, spec))
    return found

def flat_union_enum_name(type_name, discriminator):
    """Go name of the enum type a flat union's discriminator takes."""
    return f'{type_name}{pascal_case(discriminator)}'

_FLAT_UNION_TYPES_CACHE = None

def flat_union_discriminator_types():
    """{(Go struct name, JSON discriminator): enum type name} for flat unions."""
    global _FLAT_UNION_TYPES_CACHE
    if _FLAT_UNION_TYPES_CACHE is None:
        _FLAT_UNION_TYPES_CACHE = {
            (name, spec['discriminator']): flat_union_enum_name(name, spec['discriminator'])
            for name, _, _, spec in flat_union_tool_responses()
        }
    return _FLAT_UNION_TYPES_CACHE

def field_go_type_info(type_name, json_name, prop, required_set):
    """Return the generated field type and fallback reason for a struct field."""
    hint_key = (type_name, json_name)
    flat_enum = flat_union_discriminator_types().get(hint_key)
    has_hint = hint_key in INLINE_TYPE_HINTS
    direct_enum_ref = bool(flat_enum) or (
        not has_hint and '$ref' in prop and is_enum_ref(prop['$ref'])
    )
    if flat_enum:
        # The discriminator of a flat union is its generated enum type.
        go_type, reason = flat_enum, None
    elif has_hint:
        hint_type = INLINE_TYPE_HINTS[hint_key]
        if prop.get('type', '') == 'array':
            go_type = f'[]{hint_type}'
        else:
            go_type = hint_type
        reason = 'inline_type_hint' if contains_dynamic_any(go_type) else None
    else:
        go_type, reason = resolve_go_type_info(prop, json_name in required_set)

    is_required = json_name in required_set
    if not is_required and go_type == 'bool':
        go_type = '*bool'
    elif not is_required and should_pointer_optional_type(go_type) and not direct_enum_ref:
        go_type = f'*{go_type}'
    elif (not is_required and go_type in ('int', 'float64') and not has_hint
          and (type_name, json_name) not in legacy_value_numbers()
          and schema_allows_zero(prop)):
        # An optional number whose zero the schema allows: a value with omitempty
        # cannot send a real 0, and the type cannot change once callers use it.
        go_type = f'*{go_type}'
    kept = KEPT_FIELD_SHAPES.get(hint_key, {}).get('go_type')
    if kept:
        go_type = kept
    if hint_key in POINTER_SLICE_FIELDS:
        if not go_type.startswith('[]'):
            raise ValueError(f'POINTER_SLICE_FIELDS{hint_key}: {go_type} is not a slice')
        go_type = '*' + go_type
    return go_type, reason

def accepts_null_field(type_name, json_name, prop, required_set, go_type):
    """True when the struct gets `json_name` in its NullFields list: the property
    is optional, its schema accepts null, the struct is one that only requests
    reach, and the field is not already a three-state type."""
    return (
        json_name not in required_set
        and not go_type.startswith('Optional[')
        and schema_has_null_branch(prop)
        and type_name in request_only_struct_names()
    )


def _doc_comment(text, indent='\t'):
    return '\n'.join(
        f'{indent}// {line}'
        for line in textwrap.wrap(text, width=76, break_long_words=False, break_on_hyphens=False)
    )


def null_fields_declaration(go_names):
    """The NullFields field, with its doc comment, of a generated struct. Its
    `adcp` tag names the fields the list accepts (adcp/v3/sendfields.go reads it)."""
    doc = (
        f'NullFields is a list of Go field names (e.g. "{go_names[0]}") to include in '
        'requests with the JSON null value. By default, fields with empty values are '
        'omitted from requests. However, any field with an empty value appearing in '
        'NullFields is sent as null, which the schemas of these fields accept. What null '
        'means is in each field\'s schema description where the schema gives it one '
        '(for example, "null removes it"). Only the fields in this field\'s adcp tag '
        'can be named: they are the ones whose schemas accept null. '
        'It is an error if a field in this list has a non-empty value, is not in the '
        'tag, or is not a field of this struct. The list is for sending: decoding does '
        'not fill it, so a received null is read as not sent. See sendfields.go.'
    )
    return f'{_doc_comment(doc)}\n\tNullFields []string `json:"-" adcp:"{",".join(go_names)}"`'


def send_fields_methods(name):
    """MarshalJSON of a struct that carries NullFields. It is encode-only: no
    UnmarshalJSON, so decoding is what encoding/json does for the plain struct."""
    return (
        f'// MarshalJSON encodes {name} as encoding/json does, and adds each field that\n'
        '// NullFields lists as null. It returns an error for an entry it cannot send.\n'
        f'func (s {name}) MarshalJSON() ([]byte, error) {{\n'
        f'\ttype noMethod {name}\n'
        f'\treturn marshalSendFields[{name}](noMethod(s))\n'
        '}\n'
    )


# The adcp/v3 module stays source-compatible across schema bundle bumps: a
# bundle may add fields and types, but a Go caller of the previous release must
# keep compiling and must keep getting the same bytes on the wire. The three
# tables below are the generator's only way to hold a shape the new bundle would
# change; each entry states why. A hand edit to types_gen.go is never the answer.

# Protocol-envelope fields a union branch keeps as struct fields. 3.3 moved
# these from the branches to the response root (`allOf` core/protocol-envelope,
# adcontextprotocol/adcp#8547), which a branch struct does not inherit. They
# stay valid on the wire (the branches are open and the root composes the
# envelope), so dropping the field would silently lose them and break callers
# that set them. Each field is read from the envelope schema.
ENVELOPE_FIELDS = {
    # CreateMediaBuySubmittedResponse(taskID, message) sets it.
    'CreateMediaBuySubmitted': ('message',),
    'CommitmentError': ('replayed',),
    'CommitmentSubmitted': ('message', 'replayed'),
    'CommittedMediaBuy': ('replayed',),
    'ControlApplied': ('replayed',),
    'ControlError': ('replayed',),
    'ControlSubmitted': ('message', 'replayed'),
    # comply_test_controller branches: the root composes the envelope, whose
    # `message` is how a controller acknowledges a scenario.
    'ForcedDirectiveSuccess': ('message',),
    'SeedSuccess': ('message',),
    'SimulationSuccess': ('message',),
    'StateTransitionSuccess': ('message',),
}
ENVELOPE_SCHEMA = 'core/protocol-envelope.json'

# Fields whose Go shape stays as the previous bundle generated it, because the
# new schema would change the type or the json tag of a field callers already
# use. `go_type` keeps the Go type, `omit` keeps the tag option ('' for none).
# Either key may be left out to take the generated value.
KEPT_FIELD_SHAPES = {
    ('ReportingWebhook', 'authentication'): {
        'go_type': 'LegacyWebhookAuthentication',
        'omit': 'omitzero',
        'reason': 'authentication is optional from 3.3 (an absent block means the seller signs under '
                  'signing_profile) and was required before. A pointer would change the type of a field '
                  'callers set; the value type stays and omitzero drops the zero value, which the '
                  'schema rejects anyway (schemes needs an item).',
    },
    ('ArtifactWebhookConfig', 'authentication'): {
        'go_type': 'LegacyWebhookAuthentication',
        'omit': 'omitzero',
        'reason': 'same as ReportingWebhook.authentication: optional from 3.3, kept a value, '
                  'zero value omitted.',
    },
    ('DemographicPredicate', 'age'): {
        'go_type': 'DemographicAgeRange',
        'omit': 'omitzero',
        'reason': 'age was required and is now one of two alternatives (age or gender). The value type '
                  'stays; omitzero drops a zero range, which the schema rejects (at least one bound is '
                  'required), so a gender-only predicate is expressible.',
    },
    ('CanonicalAvailableAction', 'sla'): {
        'go_type': '*SlaWindow',
        'reason': 'the report_media_buy_issue branch narrows sla to EscalationSla (response_max '
                  'required, completion_max forbidden) while the other branches use SlaWindow. '
                  'SlaWindow holds both, and the existing field type does not change.',
    },
    ('CanonicalAvailableAction', 'mode'): {
        'go_type': 'CanonicalMediaBuyActionMode',
        'reason': 'the report_media_buy_issue branch pins mode to the const seller_managed, which the '
                  'union flattening reads as a plain string; the enum alias stays so the field keeps '
                  'its documented type (an alias of string, so no caller sees a difference).',
    },
    # status became required on these responses from 3.3 (protocol envelope) and
    # is a new field here. It stays omitempty so a caller that never sets it
    # sends the bytes it sent before, not an empty string; the response builders
    # set it, as they do for every other response.
    ('CheckGovernanceResponse', 'status'): {
        'omit': 'omitempty',
        'reason': 'new in 3.3 and required by the protocol envelope; omitempty keeps what an '
                  'existing caller sends unchanged.',
    },
    ('ListProductsResponse', 'status'): {
        'omit': 'omitempty',
        'reason': 'see CheckGovernanceResponse.status.',
    },
    ('ReportPlanOutcomeResponse', 'status'): {
        'omit': 'omitempty',
        'reason': 'see CheckGovernanceResponse.status.',
    },
    ('DeclineProposalsResponse', 'status'): {
        'omit': 'omitempty',
        'reason': 'status is required on every response from 3.3 (protocol envelope). The tag stays '
                  'omitempty so a caller that leaves it empty keeps sending what it sent before '
                  'instead of an empty string; the response builders set it.',
    },
    ('RefineProposalsData', 'status'): {
        'omit': 'omitempty',
        'reason': 'see DeclineProposalsResponse.status.',
    },
    ('RequestProposalsResponse', 'status'): {
        'omit': 'omitempty',
        'reason': 'see DeclineProposalsResponse.status.',
    },
}
# `impressions` is required by every delivery-metrics shape in 3.2 and optional
# from 3.3 ("an absent value means the seller did not measure impressions for the
# row; it does not mean zero"). omitempty would turn a measured zero into
# "not measured", so these keep the tag. A pointer would change the field type.
for _impressions_type in (
    'MediaBuyDailyBreakdown',
    'PackageAudienceDelivery',
    'PackageCatalogItemDelivery',
    'PackageCreativeDelivery',
    'PackageDailyBreakdown',
    'PackageDevicePlatformDelivery',
    'PackageDeviceTypeDelivery',
    'PackageGeoDelivery',
    'PackageKeywordDelivery',
    'PackagePlacementDelivery',
):
    KEPT_FIELD_SHAPES[(_impressions_type, 'impressions')] = {
        'omit': '',
        'reason': 'impressions is optional from 3.3, and omitempty would turn a measured zero into '
                  '"not measured"; the tag stays as it was.',
    }

# Slice fields 3.3 adds to structs that are comparable today. A slice field makes
# a comparable struct stop being comparable, so `a == b` and use as a map key
# stop compiling for existing callers. The field is a pointer to a slice with
# omitempty instead: nil is absent, and the struct stays comparable. Decoding and
# encoding are lossless; the cost is one dereference.
POINTER_SLICE_FIELDS = {
    ('ProductIdentity', 'match_keys'): 'ProductIdentity is comparable',
    ('ListAccountsRequest', 'request_ids'): 'ListAccountsRequest is comparable',
    ('CanonicalProposal', 'holds'): 'CanonicalProposal is comparable',
}


# Types whose schema offers two exclusive forms of one value, where the first
# form is required in an earlier bundle and its fields are plain values. The
# struct carries the fields of both forms with omitempty (so a tool's inferred
# input schema does not make either form required), and MarshalJSON writes one
# form: the first form's fields are always written, as they were when they were
# required, so a zero value such as hour 0 is not dropped; the second form is
# written only when one of its fields is set. Setting both is an error.
ALTERNATIVE_FORMS = {
    'DaypartTarget': {
        'forms': (
            ('hours', ('start_hour', 'end_hour')),
            ('clock', ('start_time', 'end_time')),
        ),
        'reason': 'whole hours (start_hour, end_hour) were required before 3.3; 3.3 adds minute-resolution '
                  'clock times (start_time, end_time) as the other form of the same window.',
    },
}


def schema_to_struct(name, schema):
    """Convert a JSON schema to a Go struct definition string."""
    props = schema_properties(schema)
    envelope_fields = ENVELOPE_FIELDS.get(name, ())
    if envelope_fields:
        envelope = load_schema_spec(ENVELOPE_SCHEMA).get('properties', {})
        props = OrderedDict(props)
        for json_name in envelope_fields:
            if json_name not in envelope:
                raise ValueError(f'ENVELOPE_FIELDS[{name!r}]: {ENVELOPE_SCHEMA} has no {json_name!r}')
            props.setdefault(json_name, envelope[json_name])
    required_set = schema_required_names(schema)
    _OBJECT_REF_ALIAS_VIOLATIONS.extend(object_ref_scalar_alias_violations(name, schema))
    flat = flat_required_union(schema) if _is_tool_response_object(schema) else None
    flat_conditional = flat_union_conditional_fields(flat) if flat else []

    alt_forms = ALTERNATIVE_FORMS.get(name)
    alt_form_fields = {j for _, names in alt_forms['forms'] for j in names} if alt_forms else set()
    field_info = []
    fields = []
    null_names = []
    for json_name, prop in props.items():
        if not isinstance(prop, dict):
            continue

        go_name = pascal_case(json_name)

        go_type, _ = field_go_type_info(name, json_name, prop, required_set)
        is_required = json_name in required_set
        if accepts_null_field(name, json_name, prop, required_set, go_type):
            null_names.append(go_name)

        omit = 'omitempty' if not is_required else ''
        kept_omit = KEPT_FIELD_SHAPES.get((name, json_name), {}).get('omit')
        if kept_omit is not None:
            omit = kept_omit
        if alt_forms and json_name in alt_form_fields:
            omit = 'omitempty'
        if flat and json_name in flat_conditional and go_type.startswith(('[]', 'map[')):
            # omitzero, not omitempty: nil is absent and an empty non-nil value
            # is sent, as a branch that requires the field needs for an empty page.
            omit = 'omitzero'
        tag = f'`json:"{json_name}'
        if omit:
            tag += f',{omit}'
        tag += '"`'

        desc = safe_comment(field_description(name, json_name, prop), 80)
        comment = f' // {desc}' if desc else ''

        deprecated = deprecated_comment(prop)
        if deprecated:
            fields.append(f'\t// {deprecated}')
        if (name, json_name) in POINTER_SLICE_FIELDS:
            fields.append(
                f'\t// A pointer to a slice, so that {POINTER_SLICE_FIELDS[(name, json_name)]} '
                'and stays so; nil omits the field.'
            )
        if flat and json_name in flat_conditional and go_type.startswith(('[]', 'map[')):
            values = [
                b['value'] for b in flat['branches'] if json_name in b['required']
            ]
            if values:
                fields.append(
                    f'\t// For {" and ".join(values)}, send a non-nil empty '
                    f'{"slice" if go_type.startswith("[]") else "map"} for an '
                    'empty value; nil omits the key and Validate reports it.'
                )
        fields.append(f'\t{go_name} {go_type} {tag}{comment}')
        field_info.append((go_name, go_type, json_name, omit))

    if null_names:
        fields.append(null_fields_declaration(null_names))

    desc = safe_comment(
        INLINE_SCHEMA_DESCRIPTIONS.get(name, '') or schema.get('description', ''),
        100,
    )
    doc = f'// {name} — {desc}\n' if desc else ''
    out = f'{doc}type {name} struct {{\n' + '\n'.join(fields) + '\n}\n'
    if alt_forms:
        out += '\n' + alternative_forms_methods(name, alt_forms, field_info, required_set)
    if null_names:
        out += '\n' + send_fields_methods(name)
    return out

def alternative_forms_methods(name, spec, field_info, required_set):
    """MarshalJSON for a type with two exclusive forms (see ALTERNATIVE_FORMS).

    Each form is written through a struct that lists the type's fields in their
    schema order, the other form's fields left out and this form's fields
    carrying no omitempty. The first form therefore encodes exactly as the
    type did when its fields were required."""
    forms = spec['forms']
    info = {j: (go_name, go_type) for go_name, go_type, j, _ in field_info}
    names = {j: info[j][0] for _, js in forms for j in js}
    for _, js in forms:
        for j in js:
            if j not in info:
                raise ValueError(f'ALTERNATIVE_FORMS[{name!r}]: no field {j!r}')

    def present(j):
        go_name, go_type = info[j]
        if go_type in ('int', 'int64', 'float64'):
            return f'v.{go_name} != 0'
        if go_type == 'string':
            return f'v.{go_name} != ""'
        raise ValueError(f'ALTERNATIVE_FORMS[{name!r}]: field {j!r} has unsupported type {go_type}')

    flags = {label: ' || '.join(present(j) for j in js) for label, js in forms}
    (first_label, first_js), (second_label, second_js) = forms

    def form_struct(label, js, ind):
        lines = []
        for go_name, go_type, j, omit in field_info:
            if j in names and j not in js:
                continue
            tag = f'json:"{j}"' if j in js else f'json:"{j}' + (f',{omit}' if omit else '') + '"'
            lines.append(f'{ind}\t{go_name} {go_type} `{tag}`')
        return lines

    def literal(js):
        return ', '.join(f'v.{go_name}' for go_name, _, j, _ in field_info if j not in names or j in js)

    parts = [f'// MarshalJSON writes {name} in one of its two forms: ' + ' or '.join(
        f'{label} ({", ".join(js)})' for label, js in forms) + '.',
             f'// The {first_label} form is written whenever the {second_label} form is not used, with its fields',
             '// always present as they were when they were required, so a zero value such as hour 0 is kept.',
             f'// Setting both forms is an error.',
             f'func (v {name}) MarshalJSON() ([]byte, error) {{',
             f'\t{first_label} := {flags[first_label]}',
             f'\t{second_label} := {flags[second_label]}',
             f'\tif {first_label} && {second_label} {{',
             f'\t\treturn nil, fmt.Errorf("{name}: ({", ".join(first_js)}) and ({", ".join(second_js)}) are mutually exclusive")',
             '\t}',
             f'\tif {second_label} {{',
             '\t\treturn json.Marshal(struct {']
    parts += form_struct(second_label, second_js, '\t')
    parts += ['\t\t}{' + literal(second_js) + '})', '\t}', '\treturn json.Marshal(struct {']
    parts += form_struct(first_label, first_js, '')
    parts += ['\t}{' + literal(first_js) + '})', '}', '']
    return '\n'.join(parts)

def _flat_union_presence(name, json_name, go_type, enum_types):
    """Go test for "this field was sent" on a flat union struct, as
    `(is_set, is_unset)` expressions over the field value `v`.

    Only types whose zero value cannot be a real value qualify: a string, a
    slice, a map, a pointer, `any`. A required `int`, `float64` or `bool` has no
    absent state in Go, so a Validate could not check it; that is refused
    rather than skipped, because a silent gap is how a rule goes unenforced."""
    string_like = go_type == 'string' or go_type in enum_types or (
        go_type in scalar_alias_go_names() and go_type not in ('int', 'float64', 'bool')
    )
    if string_like:
        return '!= ""', '== ""'
    if go_type.startswith(('[]', 'map[', '*')) or go_type == 'any':
        return '!= nil', '== nil'
    raise ValueError(
        f'{name}.{json_name} is {go_type}, whose zero value is a valid value, '
        'so a flat union Validate cannot tell it from absent; give the field a '
        'pointer type in INLINE_TYPE_HINTS'
    )

def flat_union_methods(name, schema, spec):
    """Validate for a flat union struct.

    Validate states, per discriminator value, what the oneOf branches say: the
    fields every branch requires are checked first, then the branch's own
    required set and its `not: {required}` set. An unknown discriminator value
    is only reported under WithStrictEnums, like every other flattened oneOf in
    this package (validation.go), because a newer seller may send a new value.

    A top-level array-form `dependencies` (a key whose presence requires other
    fields) is checked after the branches, for any discriminator value.

    Presence is Go's: a string is present when non-empty (stricter than the
    schema, which only requires the key; validation.go's convention), a slice,
    map or pointer when non-nil. The struct tags a conditional slice or map
    `omitzero`, so a non-nil empty one is sent as [] and agrees with Validate.

    Under WithStrictEnums a plain string field whose schema has an `enum` (such
    as cache_scope) is also checked against it.
    """
    disc = spec['discriminator']
    props = schema_properties(schema)
    required_set = schema_required_names(schema)
    enum_name = flat_union_enum_name(name, disc)
    enum_types = {enum_name}
    consts = {value: const for const, value in enum_members(enum_name, spec['enum'])}

    def field_info(json_name):
        go_type, _ = field_go_type_info(name, json_name, props[json_name], required_set)
        return pascal_case(json_name), go_type

    lines = []

    shared = [disc] + [f for f in spec['shared_required'] if f != disc]
    lines += [
        f'// Validate checks what the oneOf in {name}\'s schema adds to its field types:',
        f'// the fields every {disc} requires, then the fields the {disc} in',
        f'// hand requires or forbids. {name} is one flat struct, so Go\'s zero',
        '// values cannot enforce them. An empty string counts as missing, which is',
        '// stricter than the schema (it only requires the key) and matches the other',
        '// validators in this package; a nil slice or map is missing, an empty one is',
        '// present. It is opt-in and forward-compatible: a value outside the current',
        '// enum is accepted (only the shared fields are checked for it) unless',
        '// WithStrictEnums is supplied, which reports it.',
        *[
            f'// {d["key"]} present requires {", ".join(d["required"])} (the schema\'s dependencies).'
            for d in spec['dependencies']
        ],
        f'func (r {name}) Validate(opts ...ValidationOption) []ValidationIssue {{',
        '\tcfg := newValidationConfig(opts)',
        '\tvar issues []ValidationIssue',
    ]
    for json_name in shared:
        go_name, go_type = field_info(json_name)
        _, unset = _flat_union_presence(name, json_name, go_type, enum_types)
        lines += [
            f'\tif r.{go_name} {unset} {{',
            f'\t\tissues = appendRequired(issues, "{json_name}")',
            '\t}',
        ]
    for json_name, prop in props.items():
        values = prop.get('enum') if isinstance(prop, dict) else None
        go_name, go_type = field_info(json_name) if isinstance(prop, dict) else (None, None)
        if (
            json_name == disc or go_type != 'string'
            or not isinstance(values, list) or not values
            or not all(isinstance(v, str) for v in values)
        ):
            continue
        cases = ', '.join(json.dumps(v) for v in values)
        lines += [
            f'\tif cfg.strictEnums && r.{go_name} != "" {{',
            f'\t\tswitch r.{go_name} {{',
            f'\t\tcase {cases}:',
            '\t\tdefault:',
            f'\t\t\tissues = appendUnknownEnum(issues, "{json_name}")',
            '\t\t}',
            '\t}',
        ]
    lines.append(f'\tswitch r.{pascal_case(disc)} {{')
    for branch in spec['branches']:
        lines.append(f'\tcase {consts[branch["value"]]}:')
        for json_name in branch['required']:
            go_name, go_type = field_info(json_name)
            _, unset = _flat_union_presence(name, json_name, go_type, enum_types)
            lines += [
                f'\t\tif r.{go_name} {unset} {{',
                f'\t\t\tissues = appendRequired(issues, "{json_name}")',
                '\t\t}',
            ]
        for json_name in branch['forbidden']:
            go_name, go_type = field_info(json_name)
            is_set, _ = _flat_union_presence(name, json_name, go_type, enum_types)
            lines.append(
                f'\t\tissues = appendUnsupportedIfSet(issues, "{json_name}", r.{go_name} {is_set})'
            )
    lines += [
        '\tdefault:',
        f'\t\tif cfg.strictEnums && r.{pascal_case(disc)} != "" {{',
        f'\t\t\tissues = appendUnknownVariant(issues, "{disc}")',
        '\t\t}',
        '\t}',
    ]
    if spec['dependencies']:
        # After the switch, so a dependent a branch already reported missing is
        # not reported twice.
        lines += [
            '\treported := func(field string) bool {',
            '\t\tfor _, issue := range issues {',
            '\t\t\tif issue.Field == field && issue.Code == "REQUIRED_FIELD" {',
            '\t\t\t\treturn true',
            '\t\t\t}',
            '\t\t}',
            '\t\treturn false',
            '\t}',
        ]
    for dependency in spec['dependencies']:
        key_name, key_type = field_info(dependency['key'])
        key_set, _ = _flat_union_presence(name, dependency['key'], key_type, enum_types)
        lines.append(f'\tif r.{key_name} {key_set} {{')
        for json_name in dependency['required']:
            go_name, go_type = field_info(json_name)
            _, unset = _flat_union_presence(name, json_name, go_type, enum_types)
            lines += [
                f'\t\tif r.{go_name} {unset} && !reported("{json_name}") {{',
                f'\t\t\tissues = appendRequired(issues, "{json_name}")',
                '\t\t}',
            ]
        lines.append('\t}')
    lines += ['\treturn issues', '}']
    return '\n'.join(lines) + '\n'

def is_tool_response_schema(path):
    return Path(path).stem.endswith('-response')

def resolve_composed_union(schema, _seen=None):
    """Find a top-level oneOf that `schema` reaches only through `$ref` and `allOf`.

    `media-buy/accept-proposal-response.json` is `allOf: [{"$ref":
    "media-buy-commitment-response.json"}]`, and the referenced file is the
    discriminated oneOf. Returns `(schema path, union schema)` for that file, or
    None when `schema` is not a pure pass-through to a union:

    - a schema with its own `oneOf`, `anyOf` or `properties` is not a pass-through
      (a top-level oneOf is handled directly);
    - an `allOf` may carry other branches only when they are validation-only
      (no properties, no `$ref`), such as `not.required` or `if`/`then`;
    - only whole-file `$ref`s are followed, never a JSON Pointer fragment, because
      the Go type needs a schema file to take its name from.
    """
    if not isinstance(schema, dict):
        return None
    if _seen is None:
        _seen = set()
    if 'oneOf' in schema or 'anyOf' in schema or schema.get('properties'):
        return None

    ref = schema.get('$ref')
    if isinstance(ref, str):
        if '#' in ref:
            return None
        rel = ref_to_schema_path(ref)
        if not rel or rel in _seen:
            return None
        _seen.add(rel)
        target = load_schema(rel)
        if isinstance(target, dict) and 'oneOf' in target:
            return rel, target
        return resolve_composed_union(target, _seen)

    branches = schema.get('allOf')
    if not isinstance(branches, list):
        return None
    found = None
    for branch in branches:
        if not isinstance(branch, dict):
            return None
        hit = resolve_composed_union(branch, _seen)
        if hit is not None:
            if found is not None:
                return None
            found = hit
        elif '$ref' in branch or schema_properties(branch):
            return None
    return found

def tool_union_composition(path, schema):
    """Return `(union name, union path, union schema)` for a tool response that
    only passes through to a union (see resolve_composed_union), else None."""
    if not is_tool_response_schema(path):
        return None
    hit = resolve_composed_union(schema)
    if hit is None:
        return None
    union_path, union_schema = hit
    return _schema_type_name(union_path), union_path, union_schema

def composed_union_target_paths():
    """Schema files that tool responses reach as a union through `$ref`/`allOf`."""
    paths = set()
    for rel in TOOL_SCHEMAS:
        if not schema_exists(rel):
            continue
        composition = tool_union_composition(rel, load_schema(rel))
        if composition:
            paths.add(composition[1])
    return paths

def composed_union_alias_to_type(name, union_name, schema):
    """Generate the Go alias a pass-through tool response has for its union."""
    desc = safe_comment(schema.get('description', ''), 100)
    doc = f'// {name} — {desc}\n' if desc else f'// {name} is a {union_name}.\n'
    return f'{doc}type {name} = {union_name}\n'

def composed_union_variant_items(union_name, union_path, union_schema, generated):
    """Variants of a composed union, refusing a name another type already owns."""
    items = top_level_union_variant_items(union_name, union_schema, union_path)
    for idx, (vname, variant) in enumerate(items):
        if vname in generated:
            raise ValueError(
                f'{union_name} variant {vname} ({union_path}#/oneOf/{idx}) '
                'collides with another generated or hand-written type; '
                'rename the variant title upstream or hand-write the union'
            )
        generated.add(vname)
        yield idx, vname, variant

def validate_top_level_tool_union(name, schema, schema_path):
    if not is_tool_response_schema(schema_path):
        raise ValueError(
            f'{name} in {schema_path} is a top-level tool oneOf request; '
            'add explicit request-union generation before emitting it'
        )
    return top_level_union_variants(name, schema, schema_path)

def union_variant_go_name(title):
    """Go type name for a oneOf branch title.

    A title that is already a Go identifier (`CreateMediaBuySuccess`) is used as
    written. A title with spaces (`Committed Media Buy`) is PascalCased word by
    word (`CommittedMediaBuy`).
    """
    if not title or re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', title):
        return title
    words = re.findall(r'[A-Za-z0-9]+', title)
    name = ''.join(word[0].upper() + word[1:] for word in words)
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9]*', name):
        raise ValueError(
            f'oneOf branch title {title!r} cannot be converted to a Go type name'
        )
    return name

def top_level_union_variant_items(name, schema, schema_path=None):
    """Return `(go name, branch schema)` for each branch of a top-level oneOf."""
    variants = []
    seen = set()
    location = f' in {schema_path}' if schema_path else ''
    for idx, variant in enumerate(schema.get('oneOf', [])):
        title = variant.get('title', '')
        if not title:
            raise ValueError(
                f'{name}{location} oneOf branch {idx} must have a title '
                'so Go can generate a named variant'
            )
        vname = union_variant_go_name(title)
        if not has_struct_fields(variant):
            raise ValueError(
                f'{name}{location} oneOf branch {idx} ({vname}) must define '
                'object properties so Go can generate a variant struct'
            )
        if vname in seen:
            raise ValueError(
                f'{name}{location} oneOf branch {idx} repeats variant {vname}'
            )
        seen.add(vname)
        variants.append((vname, variant))
    return variants

def top_level_union_variants(name, schema, schema_path=None):
    """Return generated variant names for a top-level oneOf schema."""
    return [
        vname for vname, _ in top_level_union_variant_items(name, schema, schema_path)
    ]

def union_interface_to_type(name, schema, schema_path=None):
    """Generate a closed Go interface for a top-level response union."""
    top_level_union_variants(name, schema, schema_path)
    marker = f'is{name}'
    return '\n'.join([
        f'// {name} is a discriminated union — use one of the generated variant structs.',
        f'type {name} interface {{',
        f'\t{marker}()',
        '}',
    ]) + '\n'

def union_marker_methods(name, schema, schema_path=None):
    """Generate marker methods for the variants of a top-level response union."""
    marker = f'is{name}'
    lines = []
    for vname in top_level_union_variants(name, schema, schema_path):
        lines.append(f'func ({vname}) {marker}() {{}}')
    return '\n'.join(lines) + '\n'

def scalar_or_array_union_to_type(name, schema):
    """Generate a Go helper for a `scalar or []scalar` JSON union."""
    elem_type = scalar_union_go_type(schema)
    if not elem_type:
        raise ValueError(f'{name} is not a supported scalar-or-array union')
    desc = safe_comment(schema.get('description', ''), 100)
    doc = f'// {name} — {desc}\n' if desc else ''
    doc += (
        f'// {name} preserves unknown values for forward compatibility.\n'
        '// It validates only scalar-or-array shape and array cardinality.\n'
    )
    accepts_empty = schema_accepts_empty_array(schema)
    reject_empty = '' if accepts_empty else f'''\tif len(v) == 0 {{
\t\treturn nil, fmt.Errorf("{name} must contain at least one value")
\t}}
'''
    reject_empty_unmarshal = '' if accepts_empty else f'''\tif len(many) == 0 {{
\t\treturn fmt.Errorf("{name} must contain at least one value")
\t}}
'''
    empty_constructor = '' if accepts_empty else f'''\tif len(values) == 0 {{
\t\treturn nil
\t}}
'''
    # append to a zero-length literal keeps the no-arg constructor non-nil.
    constructor_value = f'append({name}{{}}, values...)' if accepts_empty else f'{name}(values)'
    if accepts_empty:
        constructor_doc = (
            f'// New{name} returns a pointer to a {name} containing values.\n'
            f'// Use nil instead of New{name}() when an optional field should be omitted.\n'
            f'// New{name}() returns a non-nil empty slice pointer that marshals as [].\n'
        )
    else:
        constructor_doc = (
            f'// New{name} returns a pointer to a {name} containing values.\n'
            '// It returns nil when called with no values so optional fields omit instead\n'
            '// of triggering a MarshalJSON error on a schema-invalid empty array.\n'
        )
    return f'''{doc}type {name} []{elem_type}

{constructor_doc}\
func New{name}(values ...{elem_type}) *{name} {{
{empty_constructor}\tv := {constructor_value}
\treturn &v
}}

func (v {name}) MarshalJSON() ([]byte, error) {{
{reject_empty}\tif len(v) == 1 {{
\t\treturn json.Marshal(v[0])
\t}}
\treturn json.Marshal([]{elem_type}(v))
}}

func (v *{name}) UnmarshalJSON(data []byte) error {{
\tif string(data) == "null" {{
\t\treturn fmt.Errorf("{name} cannot be null")
\t}}
\tvar single {elem_type}
\tif err := json.Unmarshal(data, &single); err == nil {{
\t\t*v = {name}{{single}}
\t\treturn nil
\t}}
\tvar many []{elem_type}
\tif err := json.Unmarshal(data, &many); err != nil {{
\t\treturn err
\t}}
\t{reject_empty_unmarshal.strip()}
\t*v = {name}(many)
\treturn nil
}}
'''

def supported_union_schemas(skip_names=None):
    """Return configured union helper schemas that this generator can emit."""
    skip_names = set(skip_names or ())
    schemas = OrderedDict()
    for name, specs in UNION_SCHEMA_TYPES.items():
        if name in skip_names:
            continue
        if isinstance(specs, str):
            specs = (specs,)
        primary_schema = None
        try:
            loaded = [(spec, load_schema_spec(spec)) for spec in specs]
        except SCHEMA_RESOLUTION_ERRORS as e:
            raise ValueError(f'{name} has an invalid union schema pointer: {e}') from e
        elem_types = {scalar_union_go_type(schema) for _, schema in loaded}
        if len(elem_types) != 1 or None in elem_types:
            raise ValueError(f'{name} union schemas are not equivalent scalar-or-array unions')
        if len({schema_accepts_empty_array(schema) for _, schema in loaded}) != 1:
            raise ValueError(f'{name} union array constraints differ')
        for spec, schema in loaded:
            description = schema.get('description', '')
            # Prefer the shortest shared helper doc when one field description
            # includes request-specific defaults that do not apply everywhere.
            if primary_schema is None or len(description) < len(primary_schema.get('description', '')):
                primary_schema = schema
        schemas[name] = primary_schema
    return schemas

def enum_members(name, values):
    """Return `(const_name, value)` entries this generator can safely emit."""
    members = []
    seen_const_names = {}
    for v in values:
        if not isinstance(v, str):
            raise ValueError(f'{name} enum value {v!r} is not a string')
        if v == '':
            raise ValueError(f'{name} enum value must not be empty')
        # Replace dots and other invalid chars for Go identifiers
        safe_v = v.replace('.', '_').replace('-', '_').replace(' ', '_').replace('/', '_')
        const_name = name + pascal_case(safe_v)
        if not re.match(r'^[A-Za-z_][A-Za-z0-9_]*$', const_name):
            raise ValueError(f'{name} enum value {v!r} cannot be converted to a Go identifier')
        if const_name in seen_const_names:
            raise ValueError(
                f'{name} enum values {seen_const_names[const_name]!r} and {v!r} '
                f'both convert to {const_name}'
            )
        seen_const_names[const_name] = v
        members.append((const_name, v))
    return members

def enum_to_type(name, desc, values):
    """Generate a Go enum alias, constants, and opt-in validation helpers."""
    lines = []
    members = enum_members(name, values)

    # Enum overrides are total replacements for schema docs that truncate poorly.
    desc = ENUM_DESCRIPTION_OVERRIDES.get(name, desc)
    lines.append(f'// {name} — {safe_comment(desc, 80)}' if desc else f'// {name} enum values')
    lines.append(f'type {name} = string')
    lines.append('const (')
    for const_name, value in members:
        lines.append(f'\t{const_name} {name} = "{value}"')
    lines.append(')')
    lines.append('')

    constants = ', '.join(const_name for const_name, _ in members)
    lines.append(f'// Known{name}Values returns the current schema-defined values for {name}.')
    lines.append(f'func Known{name}Values() []{name} {{')
    lines.append(f'\treturn []{name}{{{constants}}}')
    lines.append('}')
    lines.append('')

    lines.append(f'// IsKnown{name} reports whether v is one of the current schema-defined {name} values.')
    lines.append('// It is an opt-in strict helper; JSON unmarshalling preserves unknown values.')
    lines.append(f'func IsKnown{name}(v {name}) bool {{')
    lines.append('\tswitch v {')
    if members:
        lines.append(f'\tcase {constants}:')
        lines.append('\t\treturn true')
    lines.append('\tdefault:')
    lines.append('\t\treturn false')
    lines.append('\t}')
    lines.append('}')
    lines.append('')

    lines.append(f'// Parse{name} returns s as {name} when s is one of the current schema-defined values.')
    lines.append('// It is an opt-in strict helper; JSON unmarshalling preserves unknown values.')
    lines.append(f'func Parse{name}(s string) ({name}, error) {{')
    lines.append(f'\tv := {name}(s)')
    lines.append(f'\tif IsKnown{name}(v) {{')
    lines.append('\t\treturn v, nil')
    lines.append('\t}')
    lines.append(f'\treturn "", fmt.Errorf("unknown {name} value")')
    lines.append('}')
    lines.append('')

    return '\n'.join(lines)

def inline_enum_origin(spec):
    schema = spec.get('schema')
    if 'one_of_kind' not in spec:
        return str(schema)
    kind = spec.get('one_of_kind')
    prop = spec.get('property')
    return f'{schema} oneOf kind={kind} property={prop}'

def load_inline_enum_schema(spec):
    schema_spec = spec.get('schema')
    if schema_spec and 'one_of_kind' not in spec and 'property' not in spec:
        # The pointer names the enum schema itself (an array's `#/items`).
        return load_schema_spec(schema_spec)
    kind = spec.get('one_of_kind')
    prop = spec.get('property')
    if not schema_spec or not kind or not prop:
        raise ValueError(f'invalid inline enum config: {spec!r}')

    schema = load_schema_spec(schema_spec)
    matches = []
    for branch in schema.get('oneOf', []):
        props = branch.get('properties', {})
        kind_schema = props.get('kind', {})
        # The resolver intentionally requires exactly one const discriminator
        # match. If upstream splits a kind into sub-variants, add a more precise
        # selector instead of picking one branch implicitly.
        # Single-value enum discriminators are also not accepted here; they fail
        # with a no-match build error until the config shape explicitly supports
        # that selector form.
        if kind_schema.get('const') == kind:
            matches.append(props.get(prop, {}))

    origin = inline_enum_origin(spec)
    if not matches:
        raise ValueError(f'{origin} did not match a oneOf branch')
    if len(matches) > 1:
        raise ValueError(f'{origin} matched multiple oneOf branches')
    return matches[0]

def open_enum_values(name, schema):
    """Return the named values of an open string enum.

    An open enum is `anyOf` with one `enum` branch and pattern-only branches
    (enums/universal-macro.json: the named macros plus GDPR_CONSENT_<gvl_id>).
    The named values become constants; values matching a pattern branch are
    valid on the wire but not "known", like any value a later schema adds.
    Any other anyOf shape is left to an explicit decision.
    """
    branches = schema.get('anyOf')
    if schema.get('type') != 'string' or not isinstance(branches, list):
        return []
    enums = [b for b in branches if 'enum' in b]
    rest = [b for b in branches if 'enum' not in b]
    if len(enums) != 1 or any(set(b) - {'pattern', 'description'} or 'pattern' not in b for b in rest):
        raise ValueError(f'{name} anyOf is not an open enum (one enum branch plus pattern-only branches)')
    return enums[0]['enum']


def generate_enums(_seen=None):
    """Generate Go string constants for all enum schemas."""
    lines = []
    seen = dict(_seen or {})

    def append_enum(name, schema, origin, error_if_empty=False):
        values = schema.get('enum', []) or open_enum_values(name, schema)
        if not values:
            if error_if_empty:
                raise ValueError(f'{origin} no longer defines enum values for {name}')
            return
        if name in seen:
            raise ValueError(f'duplicate enum type {name}: {seen[name]} and {origin}')
        seen[name] = origin
        desc = schema.get('description', '')
        lines.append(enum_to_type(name, desc, values))

    enum_dir = SCRIPT_DIR / ENUM_DIR
    if enum_dir.exists():
        for f in sorted(enum_dir.iterdir()):
            if not f.suffix == '.json':
                continue
            schema = load_schema(f)
            name = pascal_case(f.stem)
            append_enum(name, schema, str(f.relative_to(SCRIPT_DIR)))

    for name, spec in INLINE_ENUM_TYPES.items():
        try:
            schema = load_inline_enum_schema(spec)
        except ValueError as e:
            raise ValueError(f'INLINE_ENUM_TYPES[{name!r}]: {e}') from e
        origin = inline_enum_origin(spec)
        append_enum(name, schema, origin, error_if_empty=True)

    for name, path, schema, spec in flat_union_tool_responses():
        disc = spec['discriminator']
        append_enum(
            flat_union_enum_name(name, disc),
            schema_properties(schema)[disc],
            f'{path} discriminator {disc}',
            error_if_empty=True,
        )

    return '\n'.join(lines)


def generated_schema_entries():
    """Yield generated schema entries in the same ownership order as generate()."""
    generated = set(KNOWN_TYPES)

    for section, paths in (
        ('core', CORE_SCHEMAS),
        ('support', SUPPORT_SCHEMAS),
        ('auto_ref', auto_ref_schema_paths()),
    ):
        for path in paths:
            if not schema_exists(path):
                continue
            schema = load_schema(path)
            name = REF_ALIASES.get(pascal_case(Path(path).stem),
                                   pascal_case(Path(path).stem))
            if name in generated:
                continue
            generated.add(name)
            if has_struct_fields(schema):
                yield {
                    'section': section,
                    'name': name,
                    'schema': path,
                    'schema_obj': schema,
                    'kind': 'struct',
                }

    for name, spec in INLINE_SCHEMA_TYPES.items():
        if name in generated:
            continue
        generated.add(name)
        try:
            schema = load_schema_spec(spec)
        except SCHEMA_RESOLUTION_ERRORS:
            continue
        if has_struct_fields(schema):
            yield {
                'section': 'inline',
                'name': name,
                'schema': spec,
                'schema_obj': schema,
                'kind': 'struct',
            }

    for section, paths in (
        ('tool', TOOL_SCHEMAS),
        ('webhook', WEBHOOK_SCHEMAS),
    ):
        for path in paths:
            if not schema_exists(path):
                continue
            schema = load_schema(path)
            name = REF_ALIASES.get(pascal_case(Path(path).stem),
                                   pascal_case(Path(path).stem))
            if name in generated:
                continue
            generated.add(name)

            flat = tool_flat_union(path, schema) if section == 'tool' else None
            if flat:
                yield {
                    'section': section,
                    'name': name,
                    'schema': path,
                    'schema_obj': schema,
                    'kind': 'struct',
                    'flat_union': flat,
                }
                continue

            if section == 'tool' and 'oneOf' in schema:
                validate_top_level_tool_union(name, schema, path)
                yield {
                    'section': section,
                    'name': name,
                    'schema': path,
                    'schema_obj': schema,
                    'kind': 'union_interface',
                }
                for idx, variant in enumerate(schema['oneOf']):
                    vname = union_variant_go_name(variant.get('title', ''))
                    if vname and vname not in generated and has_struct_fields(variant):
                        generated.add(vname)
                        yield {
                            'section': section,
                            'name': vname,
                            'schema': f'{path}#/oneOf/{idx}',
                            'variant': vname,
                            'schema_obj': variant,
                            'kind': 'struct',
                        }
                continue

            composition = tool_union_composition(path, schema) if section == 'tool' else None
            if composition:
                union_name, union_path, union_schema = composition
                if union_name not in generated:
                    generated.add(union_name)
                    yield {
                        'section': section,
                        'name': union_name,
                        'schema': union_path,
                        'schema_obj': union_schema,
                        'kind': 'union_interface',
                    }
                    for idx, vname, variant in composed_union_variant_items(
                        union_name, union_path, union_schema, generated,
                    ):
                        yield {
                            'section': section,
                            'name': vname,
                            'schema': f'{union_path}#/oneOf/{idx}',
                            'variant': vname,
                            'schema_obj': variant,
                            'kind': 'struct',
                        }
                yield {
                    'section': section,
                    'name': name,
                    'schema': path,
                    'schema_obj': schema,
                    'kind': 'union_alias',
                    'union': union_name,
                }
                continue

            if has_struct_fields(schema):
                yield {
                    'section': section,
                    'name': name,
                    'schema': path,
                    'schema_obj': schema,
                    'kind': 'struct',
                }


def any_allowance(type_name, json_name, go_type, reason):
    """Return an allowlist explanation for intentional `any`, or None."""
    if json_name in INTENTIONAL_ANY_FIELD_NAMES:
        return f'intentional {json_name} escape hatch'
    if (type_name, json_name) in INTENTIONAL_ANY_FIELDS:
        return INTENTIONAL_ANY_FIELDS[(type_name, json_name)]
    if (type_name, json_name) in SCHEMA_32_RC_ANY_FIELDS:
        return 'known 3.2 RC generator compatibility gap'
    if 'AdcpError' in go_type:
        return 'AdCP error payload is intentionally open'
    return None


def any_coverage_report():
    """Return a structured report of generated `any` fallbacks."""
    records = []
    for entry in generated_schema_entries():
        if entry['kind'] in ('union_interface', 'union_alias'):
            continue

        schema = entry['schema_obj']
        props = schema_properties(schema)
        required_set = schema_required_names(schema)
        for json_name, prop in props.items():
            if not isinstance(prop, dict):
                continue
            go_type, reason = field_go_type_info(
                entry['name'], json_name, prop, required_set,
            )
            if not contains_dynamic_any(go_type):
                continue
            allowance = any_allowance(entry['name'], json_name, go_type, reason)
            records.append({
                'type': entry['name'],
                'section': entry['section'],
                'schema': entry['schema'],
                'variant': entry.get('variant'),
                'field': pascal_case(json_name),
                'json': json_name,
                'go_type': go_type,
                'reason': reason or 'unknown',
                'allowed': allowance is not None,
                'allowance': allowance,
            })

    by_reason = {}
    by_section = {}
    for record in records:
        by_reason[record['reason']] = by_reason.get(record['reason'], 0) + 1
        by_section[record['section']] = by_section.get(record['section'], 0) + 1

    return {
        'total_any': len(records),
        'allowed_any': sum(1 for r in records if r['allowed']),
        'unreviewed_any': sum(1 for r in records if not r['allowed']),
        'by_reason': dict(sorted(by_reason.items())),
        'by_section': dict(sorted(by_section.items())),
        'records': records,
    }


def print_any_coverage_summary(report):
    print(
        'Generated any coverage: '
        f'{report["total_any"]} total, '
        f'{report["allowed_any"]} allowed, '
        f'{report["unreviewed_any"]} unreviewed'
    )
    print()
    print('By reason:')
    for reason, count in report['by_reason'].items():
        print(f'  {reason}: {count}')
    print()
    print('Unreviewed generated any fields:')
    for record in report['records']:
        if record['allowed']:
            continue
        if record['field']:
            print(
                f'  {record["type"]}.{record["field"]} '
                f'({record["json"]}) -> {record["go_type"]} '
                f'[{record["reason"]}] '
                f'{record["schema"]}'
            )
        else:
            print(
                f'  {record["type"]} -> {record["go_type"]} '
                f'[{record["reason"]}] '
                f'{record["schema"]}'
            )

def generate():
    """Main generation function."""
    _reset_will_generate_cache()
    del _OBJECT_REF_ALIAS_VIOLATIONS[:]
    # Read pinned version
    version = "unknown"
    try:
        with open(SCRIPT_DIR / 'VERSION') as f:
            version = f.read().strip()
    except FileNotFoundError:
        pass

    print('// Code generated by generate.py from AdCP JSON schemas. DO NOT EDIT.')
    print(f'// AdCP schema version: {version}')
    print('// Source: https://github.com/adcontextprotocol/adcp/tree/main/static/schemas/source')
    print()
    print('package adcp')
    print()
    union_schemas = supported_union_schemas(skip_names=KNOWN_TYPES)
    enums = generate_enums()
    imports = []
    if union_schemas:
        imports.append('encoding/json')
    if union_schemas or enums:
        imports.append('fmt')
    if imports:
        print('import (')
        for pkg in imports:
            print(f'\t"{pkg}"')
        print(')')
        print()

    # Type aliases for $ref targets not in our core generation list
    print('// Type aliases for $ref targets from schemas not directly generated.')
    print('type AdcpError = map[string]any')
    print()

    if enums:
        print('// --- Enum types ---')
        print()
        print(enums)

    # Use KNOWN_TYPES as the skip set — single source of truth
    generated = set(KNOWN_TYPES)

    # Generate narrow union helper types.
    print('// --- Union helper types ---')
    print()
    for name, schema in union_schemas.items():
        if name in generated:
            continue
        generated.add(name)
        print(scalar_or_array_union_to_type(name, schema))

    # Generate core types
    print('// --- Core types ---')
    print()
    for path in CORE_SCHEMAS:
        if not schema_exists(path):
            print(f'// Skipped {path} (not found)', file=sys.stderr)
            continue
        schema = load_schema(path)
        name = REF_ALIASES.get(pascal_case(Path(path).stem),
                               pascal_case(Path(path).stem))
        if name in generated:
            continue
        generated.add(name)
        if has_struct_fields(schema):
            print(schema_to_struct(name, schema))

    # Generate support/helper schema types.
    print('// --- Support schema types ---')
    print()
    for path in SUPPORT_SCHEMAS:
        if not schema_exists(path):
            print(f'// Skipped {path} (not found)', file=sys.stderr)
            continue
        schema = load_schema(path)
        name = REF_ALIASES.get(pascal_case(Path(path).stem),
                               pascal_case(Path(path).stem))
        if name in generated:
            continue
        generated.add(name)
        if has_struct_fields(schema):
            print(schema_to_struct(name, schema))

    # Generate reachable object $ref schema types that are not otherwise
    # hand-curated. This is intentionally limited to object/allOf schemas so
    # broad anyOf/oneOf payload unions remain explicit decisions.
    auto_ref_paths = auto_ref_schema_paths()
    if auto_ref_paths:
        print('// --- Referenced schema types ---')
        print()
    for path in auto_ref_paths:
        if not schema_exists(path):
            print(f'// Skipped {path} (not found)', file=sys.stderr)
            continue
        schema = load_schema(path)
        name = REF_ALIASES.get(pascal_case(Path(path).stem),
                               pascal_case(Path(path).stem))
        if name in generated:
            continue
        generated.add(name)
        if has_struct_fields(schema):
            print(schema_to_struct(name, schema))

    # Generate named inline schema-pointer types.
    print('// --- Inline schema types ---')
    print()
    for name, spec in INLINE_SCHEMA_TYPES.items():
        if name in generated:
            continue
        generated.add(name)
        try:
            schema = load_schema_spec(spec)
        except SCHEMA_RESOLUTION_ERRORS as e:
            print(f'// Skipped {name} ({spec}: {e})', file=sys.stderr)
            continue
        if schema_properties(schema):
            print(schema_to_struct(name, schema))

    # Generate tool request/response types
    print('// --- Tool request/response types ---')
    print()
    for path in TOOL_SCHEMAS:
        if not schema_exists(path):
            print(f'// Skipped {path} (not found)', file=sys.stderr)
            continue
        schema = load_schema(path)

        # Derive name from path: media-buy/get-products-request.json -> GetProductsRequest
        stem = Path(path).stem  # get-products-request
        name = REF_ALIASES.get(pascal_case(stem), pascal_case(stem))
        if name in generated:
            continue
        generated.add(name)

        # A oneOf that only switches required fields is one flat struct, with
        # the discriminator's enum emitted with the other enums.
        flat = tool_flat_union(path, schema)
        if flat:
            print(schema_to_struct(name, schema))
            print(flat_union_methods(name, schema, flat))
            continue

        # Handle oneOf at top level (like preview-creative-response.json)
        if 'oneOf' in schema:
            validate_top_level_tool_union(name, schema, path)
            print(union_interface_to_type(name, schema, path))
            # Generate each variant
            for variant in schema['oneOf']:
                vname = union_variant_go_name(variant.get('title', ''))
                if vname and vname not in generated:
                    generated.add(vname)
                    if has_struct_fields(variant):
                        print(schema_to_struct(vname, variant))
            print(union_marker_methods(name, schema, path))
            continue

        # A response that only passes through to a union (allOf/$ref) gets the
        # union's interface and variants once, and an alias under its own name.
        composition = tool_union_composition(path, schema)
        if composition:
            union_name, union_path, union_schema = composition
            if union_name not in generated:
                generated.add(union_name)
                print(union_interface_to_type(union_name, union_schema, union_path))
                for _, vname, variant in composed_union_variant_items(
                    union_name, union_path, union_schema, generated,
                ):
                    print(schema_to_struct(vname, variant))
                print(union_marker_methods(union_name, union_schema, union_path))
            print(composed_union_alias_to_type(name, union_name, schema))
            continue

        if has_struct_fields(schema):
            print(schema_to_struct(name, schema))

    # Generate webhook payload types and their IdempotencyKeyPtr methods.
    # The method satisfies adcp/webhook.Payload so webhook.Marshal / Deliver
    # can fill a UUIDv4 key when the caller leaves IdempotencyKey empty.
    # Generating the method alongside the struct prevents drift — adding a
    # new webhook schema to WEBHOOK_SCHEMAS automatically extends the set of
    # types that implement Payload.
    print('// --- Webhook payload types ---')
    print()
    webhook_type_names = []
    for path in WEBHOOK_SCHEMAS:
        if not schema_exists(path):
            print(f'// Skipped {path} (not found)', file=sys.stderr)
            continue
        schema = load_schema(path)
        name = pascal_case(Path(path).stem)
        if name in generated:
            continue
        generated.add(name)
        if has_struct_fields(schema):
            # Webhook payloads must carry a required idempotency_key field
            # (adcontextprotocol/adcp#2417). Refuse to emit a method that
            # references a field the schema did not declare.
            if 'idempotency_key' not in schema_properties(schema):
                print(f'// {name}: WARNING: schema has no idempotency_key — IdempotencyKeyPtr method NOT generated', file=sys.stderr)
                print(schema_to_struct(name, schema))
                continue
            print(schema_to_struct(name, schema))
            webhook_type_names.append(name)

    if webhook_type_names:
        print('// --- Webhook Payload interface satisfaction ---')
        print('// IdempotencyKeyPtr returns a writable pointer to the payload\'s idempotency_key field')
        print('// so webhook.Marshal can fill a UUIDv4 key when the caller leaves it empty.')
        print('// Spec: adcontextprotocol/adcp#2417.')
        for name in webhook_type_names:
            print(f'func (p *{name}) IdempotencyKeyPtr() *string {{ return &p.IdempotencyKey }}')
        print()

    raise_on_object_ref_scalar_alias_violations()

def generate_round_trip_registry():
    """Go test source naming every generated struct and the schema it is
    generated from, for the round-trip test (round_trip_test.go)."""
    version = (SCRIPT_DIR / 'VERSION').read_text().strip()
    entries = sorted(
        (e['name'], e['schema']) for e in generated_schema_entries()
        if e.get('kind') == 'struct'
    )
    out = [
        '// Code generated by generate.py --round-trip-registry from AdCP JSON schemas. DO NOT EDIT.',
        f'// AdCP schema version: {version}',
        '',
        'package adcp',
        '',
        '// generatedRoundTripTypes lists every generated struct by name, with a',
        '// constructor for its Go type and the schema it is generated from.',
        'var generatedRoundTripTypes = map[string]struct {',
        '\tnew    func() any',
        '\tschema string',
        '}{',
    ]
    for name, spec in entries:
        out.append(f'\t"{name}": {{func() any {{ return new({name}) }}, "{spec}"}},')
    out.append('}')
    return '\n'.join(out) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument(
        '--round-trip-registry',
        action='store_true',
        help='emit the Go test file that registers every generated struct',
    )
    parser.add_argument(
        '--request-version-guard',
        action='store_true',
        help='emit the Go file that lists the request fields AdCP 3.3 adds, with their classes',
    )
    parser.add_argument(
        '--coverage-json',
        action='store_true',
        help='emit JSON report of generated any fallbacks instead of Go code',
    )
    parser.add_argument(
        '--coverage-summary',
        action='store_true',
        help='emit human-readable report of generated any fallbacks instead of Go code',
    )
    parser.add_argument(
        '--coverage-max-unreviewed-any',
        type=int,
        metavar='N',
        help='fail if generated unreviewed any fallbacks exceed N',
    )
    args = parser.parse_args(argv)

    if args.request_version_guard:
        import request_guard
        version = (SCRIPT_DIR / 'VERSION').read_text().strip()
        try:
            found = request_guard.new_request_fields(
                request_guard.Bundle(SCRIPT_DIR), TOOL_SCHEMAS, request_guard.load_baseline())
        except ValueError as exc:
            print(exc, file=sys.stderr)
            return 1
        try:
            result = subprocess.run(
                ['gofmt'], input=request_guard.render_go(version, TOOL_SCHEMAS, found), text=True,
                capture_output=True, check=True,
            )
        except (OSError, subprocess.CalledProcessError) as exc:
            print(f'gofmt failed while formatting the request guard table: {exc}', file=sys.stderr)
            return 1
        print(result.stdout, end='')
        return 0

    if args.round_trip_registry:
        _reset_will_generate_cache()
        supported_union_schemas(skip_names=KNOWN_TYPES)
        try:
            result = subprocess.run(
                ['gofmt'], input=generate_round_trip_registry(), text=True,
                capture_output=True, check=True,
            )
        except (OSError, subprocess.CalledProcessError) as exc:
            print(f'gofmt failed while formatting the registry: {exc}', file=sys.stderr)
            return 1
        print(result.stdout, end='')
        return 0

    if (
        args.coverage_json or
        args.coverage_summary or
        args.coverage_max_unreviewed_any is not None
    ):
        _reset_will_generate_cache()
        supported_union_schemas(skip_names=KNOWN_TYPES)
        report = any_coverage_report()
        if args.coverage_json:
            print(json.dumps(report, indent=2))
        else:
            print_any_coverage_summary(report)
        if (
            args.coverage_max_unreviewed_any is not None and
            report['unreviewed_any'] > args.coverage_max_unreviewed_any
        ):
            print(
                'Generated unreviewed any fallbacks exceed baseline: '
                f'{report["unreviewed_any"]} > '
                f'{args.coverage_max_unreviewed_any}',
                file=sys.stderr,
            )
            return 1
        return 0

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        generate()
    source = buf.getvalue()
    try:
        result = subprocess.run(
            ['gofmt'],
            input=source,
            text=True,
            capture_output=True,
            check=True,
        )
    except OSError:
        print(source, end='')
    except subprocess.CalledProcessError as exc:
        if exc.stderr:
            print(exc.stderr, file=sys.stderr, end='')
        print('gofmt failed while formatting generated Go', file=sys.stderr)
        return 1
    else:
        print(result.stdout, end='')
    return 0


if __name__ == '__main__':
    sys.exit(main())
