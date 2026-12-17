package adcp

import (
	"context"
	"errors"
	"fmt"
	"regexp"
	"time"

	"github.com/adcontextprotocol/adcp-go/adcp/v3/idempotency"
	"github.com/modelcontextprotocol/go-sdk/mcp"
)

// Register wires AdCP tool handlers onto an MCP server. Only tools with
// registered handlers are exposed. supported_protocols is auto-detected.
//
// IdempotencyReplayTTL is required (see Config docs). Register panics at
// startup if it is unset or out of range — AdCP 3.0 requires sellers to
// declare adcp.idempotency.replay_ttl_seconds in capabilities.
//
// Config.Idempotency is optional. Without it the agent does not deduplicate
// mutating tools and advertises adcp.idempotency.supported: false; set it to
// deduplicate and advertise supported: true with the replay window.
//
// Account resolution: if ResolveAccount is set, handlers that accept an
// AccountReference receive the resolved account. If the account is not found,
// the SDK returns ACCOUNT_NOT_FOUND automatically.
//
// Error handling: handlers can return adcp.NewError("CODE", opts) for typed
// AdCP errors. Plain errors become INTERNAL_ERROR.
//
// Usage:
//
//	adcp.Register(server, adcp.Config{
//	    IdempotencyReplayTTL: 24 * time.Hour,
//	    Idempotency: store, // optional; idempotency.New(...) built once, outside the server factory
//	    ResolveAccount: func(ctx context.Context, ref adcp.AccountReference) (any, error) {
//	        // The SDK validates the reference before this call (see
//	        // Config.ResolveAccount): exactly one form is set — AccountID,
//	        // or Brand+Operator. Brand is nil for an account_id reference —
//	        // branch first, and honor ref.Sandbox.
//	        var acct *db.Account
//	        if ref.AccountID != "" {
//	            acct = db.FindAccountByID(ref.AccountID)
//	        } else {
//	            acct = db.FindAccount(ref.Brand.Domain, ref.Operator)
//	        }
//	        if acct == nil {
//	            return nil, nil // unknown: the SDK sends ACCOUNT_NOT_FOUND
//	        }
//	        // Authorization is part of the lookup, not an afterthought:
//	        // the caller principal must be allowed to act for this account.
//	        if !acct.Authorizes(adcp.PrincipalFromContext(ctx)) {
//	            return nil, adcp.NewError("PERMISSION_DENIED", adcp.ErrorOptions{
//	                Message: "The caller may not act for this account.",
//	            })
//	        }
//	        return acct, nil
//	    },
//	    GetProducts: func(ctx context.Context, acct any, req *adcp.GetProductsRequest) (*adcp.ProductsData, error) {
//	        return &adcp.ProductsData{Products: catalog.Query(req.Brief)}, nil
//	    },
//	    CreateMediaBuy: func(ctx context.Context, acct any, req *adcp.CreateMediaBuyRequest) (adcp.CreateMediaBuyResponse, error) {
//	        return oms.BookCampaign(req)
//	    },
//	})
func Register(server *mcp.Server, cfg Config) {
	caps := buildCapabilities(cfg)
	if cfg.Idempotency != nil && cfg.Idempotency.TTL() != cfg.IdempotencyReplayTTL {
		panic(fmt.Sprintf("adcp.Register: Config.Idempotency TTL (%s) must equal IdempotencyReplayTTL (%s) — capabilities would advertise the wrong replay window", cfg.Idempotency.TTL(), cfg.IdempotencyReplayTTL))
	}
	// A middleware added later wraps the ones added before it, so the field
	// refusal goes first to run after the principal check: an anonymous caller
	// learns nothing about the request guard.
	if cfg.RefuseNewerFields {
		server.AddReceivingMiddleware(refuseNewerFields(caps.ADCP.SupportedVersions))
	}
	if cfg.RequirePrincipal {
		server.AddReceivingMiddleware(requirePrincipal)
	}
	idem := cfg.Idempotency
	sandbox := cfg.Sandbox

	// Capabilities (always registered)
	AddTool(server, "get_adcp_capabilities", "Returns agent capabilities",
		func(ctx context.Context, req *mcp.CallToolRequest, input GetAdcpCapabilitiesRequest) (*mcp.CallToolResult, any, error) {
			data, ok := capabilitiesForVersion(caps, input.AdcpVersion, input.AdcpMajorVersion)
			if !ok {
				result, out, err := Errorf("VERSION_UNSUPPORTED", ErrorOptions{
					Message:    "unsupported AdCP version",
					Suggestion: "Call get_adcp_capabilities without a version pin to discover supported_versions.",
					Details:    map[string]any{"supported_versions": caps.ADCP.SupportedVersions, "supported_majors": caps.ADCP.MajorVersions},
				})
				return attachContext(result, input.Context), out, err
			}
			data, ok = filterCapabilitiesByProtocols(data, input.Protocols)
			if !ok {
				result, out, err := Errorf("UNSUPPORTED_FEATURE", ErrorOptions{
					Message: "unsupported AdCP protocol",
					Field:   "protocols",
					Details: map[string]any{
						"requested_protocols": input.Protocols,
						"supported_protocols": caps.SupportedProtocols,
					},
				})
				return attachContext(result, input.Context), out, err
			}
			result, out, err := CapabilitiesResponse(data)
			return attachContext(result, input.Context), out, err
		})

	// --- Media buy tools ---

	if cfg.SyncAccounts != nil {
		addSellerTool(server, idem, "sync_accounts", "Register advertiser accounts",
			func(ctx context.Context, req *mcp.CallToolRequest, input SyncAccountsRequest) (*mcp.CallToolResult, any, error) {
				if cfg.SyncAccountsAuthorizer != nil {
					if err := cfg.SyncAccountsAuthorizer(ctx, req, input.Accounts); err != nil {
						result, out, e := errorToResult(err)
						return attachContext(result, input.Context), out, e
					}
				}
				results, err := cfg.SyncAccounts(ctx, &input)
				if err != nil {
					result, out, e := mutationErrorResult(idem, err)
					return attachContext(result, input.Context), out, e
				}
				result, out, err := SyncAccountsResponse(results, sandbox)
				return attachContext(result, input.Context), out, err
			})
	}

	if cfg.SyncGovernance != nil {
		addSellerTool(server, idem, "sync_governance", "Register governance agents",
			func(ctx context.Context, req *mcp.CallToolRequest, input SyncGovernanceRequest) (*mcp.CallToolResult, any, error) {
				results, err := cfg.SyncGovernance(ctx, &input)
				if err != nil {
					result, out, e := mutationErrorResult(idem, err)
					return attachContext(result, input.Context), out, e
				}
				result, out, err := GovernanceResponse(results)
				return attachContext(result, input.Context), out, err
			})
	}

	if cfg.GetProducts != nil {
		addSellerTool(server, idem, "get_products", "Available advertising products",
			func(ctx context.Context, req *mcp.CallToolRequest, input GetProductsRequest) (*mcp.CallToolResult, any, error) {
				acct, result := resolveAccount(ctx, cfg.ResolveAccount, input.Account)
				if result != nil {
					return result, nil, nil
				}
				data, err := cfg.GetProducts(ctx, acct, &input)
				if err != nil {
					result, out, e := errorToResult(err)
					return attachContext(result, input.Context), out, e
				}
				if data == nil {
					result, out, e := ProductsResponse(nil)
					return attachContext(result, input.Context), out, e
				}
				data.Sandbox = sandbox
				data.Context = input.Context
				result, out, err := ProductsResponse(data)
				return attachContext(result, input.Context), out, err
			})
	}

	if cfg.CreateMediaBuy != nil {
		addSellerTool(server, idem, "create_media_buy", "Create a media buy",
			func(ctx context.Context, req *mcp.CallToolRequest, input CreateMediaBuyRequest) (*mcp.CallToolResult, any, error) {
				acct, result := resolveAccount(ctx, cfg.ResolveAccount, input.Account)
				if result != nil {
					return result, nil, nil
				}
				buy, err := cfg.CreateMediaBuy(ctx, acct, &input)
				if err != nil {
					result, out, e := mutationErrorResult(idem, err)
					return attachContext(result, input.Context), out, e
				}
				buy = stampCreateMediaBuyResult(buy, sandbox, input.Context)
				result, out, err := MediaBuyResponse(buy)
				return attachContext(result, input.Context), out, err
			})
	}

	if cfg.GetMediaBuys != nil {
		addSellerTool(server, idem, "get_media_buys", "List media buys",
			func(ctx context.Context, req *mcp.CallToolRequest, input GetMediaBuysRequest) (*mcp.CallToolResult, any, error) {
				acct, result := resolveAccount(ctx, cfg.ResolveAccount, input.Account)
				if result != nil {
					return result, nil, nil
				}
				data, err := cfg.GetMediaBuys(ctx, acct, &input)
				if err != nil {
					result, out, e := errorToResult(err)
					return attachContext(result, input.Context), out, e
				}
				if data == nil {
					result, out, e := errorToResult(NewError("INTERNAL_ERROR", ErrorOptions{Message: "handler returned nil result"}))
					return attachContext(result, input.Context), out, e
				}
				if data.Sandbox == nil {
					data.Sandbox = Bool(sandbox)
				}
				data.Context = input.Context
				result, out, err := MediaBuysDataResponse(data)
				return attachContext(result, input.Context), out, err
			})
	}

	if cfg.GetDelivery != nil {
		addSellerTool(server, idem, "get_media_buy_delivery", "Delivery metrics",
			func(ctx context.Context, req *mcp.CallToolRequest, input GetMediaBuyDeliveryRequest) (*mcp.CallToolResult, any, error) {
				acct, result := resolveAccount(ctx, cfg.ResolveAccount, input.Account)
				if result != nil {
					return result, nil, nil
				}
				data, err := cfg.GetDelivery(ctx, acct, &input)
				if err != nil {
					result, out, e := errorToResult(err)
					return attachContext(result, input.Context), out, e
				}
				data.Context = input.Context
				result, out, err := DeliveryResponse(data)
				return attachContext(result, input.Context), out, err
			})
	}

	// --- Proposal negotiation ---

	if cfg.RefineProposals != nil {
		addSellerTool(server, idem, "refine_proposals", "Revise or finalize proposals",
			func(ctx context.Context, req *mcp.CallToolRequest, input RefineProposalsRequest) (*mcp.CallToolResult, any, error) {
				// refine_proposals is scoped by proposal_id and has no account field;
				// applications resolve ownership inside their proposal callback.
				var acct any
				var capability *RefinementCapability
				if caps.MediaBuy != nil {
					capability = caps.MediaBuy.ProposalRefinement
				}
				if err := ValidateRefineProposalsRequest(&input, capability); err != nil {
					result, out, e := errorToResult(err)
					return attachContext(result, input.Context), out, e
				}
				if cfg.RefineProposalsPreflight != nil {
					if err := cfg.RefineProposalsPreflight(ctx, acct, &input); err != nil {
						result, out, e := errorToResult(err)
						return attachContext(result, input.Context), out, e
					}
				}
				execute := func() (*RefineProposalsData, error) {
					data, err := cfg.RefineProposals(ctx, acct, &input)
					if err != nil {
						return nil, err
					}
					// Atomic wrappers commit only after this callback returns. Keep
					// validation here so an invalid finalize result cannot be committed
					// and then rejected by the transport layer.
					if err := VerifyRefineProposalsResponse(&input, data, time.Now()); err != nil {
						return nil, err
					}
					return data, nil
				}
				var data *RefineProposalsData
				var err error
				if input.Refinements[0].Action == "finalize" {
					if cfg.FinalizeProposalsAtomically == nil {
						err = NewError("UNSUPPORTED_FEATURE", ErrorOptions{Message: "finalize requires an atomic transaction wrapper"})
					} else {
						data, err = cfg.FinalizeProposalsAtomically(ctx, acct, &input, execute)
					}
				} else {
					data, err = execute()
				}
				if err != nil {
					result, out, e := mutationErrorResult(idem, err)
					return attachContext(result, input.Context), out, e
				}
				result, out, err := RefineProposalsResponse(data)
				return attachContext(result, input.Context), out, err
			})
	}

	// --- Reporting tools ---

	if cfg.SyncReportingStatus != nil {
		addSellerTool(server, idem, "sync_reporting_status", "Submit consumer reporting status",
			func(ctx context.Context, req *mcp.CallToolRequest, input SyncReportingStatusRequest) (*mcp.CallToolResult, any, error) {
				results, err := cfg.SyncReportingStatus(ctx, &input)
				if err != nil {
					result, out, e := mutationErrorResult(idem, err)
					return attachContext(result, input.Context), out, e
				}
				result, out, err := SyncReportingStatusResponseData(results)
				return attachContext(result, input.Context), out, err
			})
	}

	if cfg.SyncReportingReceipts != nil {
		addSellerTool(server, idem, "sync_reporting_receipts", "Submit consumer reporting receipts",
			func(ctx context.Context, req *mcp.CallToolRequest, input SyncReportingReceiptsRequest) (*mcp.CallToolResult, any, error) {
				results, err := cfg.SyncReportingReceipts(ctx, &input)
				if err != nil {
					result, out, e := mutationErrorResult(idem, err)
					return attachContext(result, input.Context), out, e
				}
				result, out, err := SyncReportingReceiptsResponseData(results)
				return attachContext(result, input.Context), out, err
			})
	}

	// --- Creative tools ---

	if cfg.ListCreativeFormats != nil {
		addSellerTool(server, idem, "list_creative_formats", "Available creative formats",
			func(ctx context.Context, req *mcp.CallToolRequest, input ListCreativeFormatsRequest) (*mcp.CallToolResult, any, error) {
				formats, err := cfg.ListCreativeFormats(ctx, &input)
				if err != nil {
					result, out, e := errorToResult(err)
					return attachContext(result, input.Context), out, e
				}
				result, out, err := CreativeFormatsResponse(formats, sandbox)
				return attachContext(result, input.Context), out, err
			})
	}

	if cfg.SyncCreatives != nil {
		addSellerTool(server, idem, "sync_creatives", "Submit creatives for review",
			func(ctx context.Context, req *mcp.CallToolRequest, input SyncCreativesRequest) (*mcp.CallToolResult, any, error) {
				results, err := cfg.SyncCreatives(ctx, &input)
				if err != nil {
					result, out, e := mutationErrorResult(idem, err)
					return attachContext(result, input.Context), out, e
				}
				result, out, err := SyncCreativesResponse(results, sandbox)
				return attachContext(result, input.Context), out, err
			})
	}

	// --- Signals tools ---

	if cfg.GetSignals != nil {
		addSellerTool(server, idem, "get_signals", "Discover available signals",
			func(ctx context.Context, req *mcp.CallToolRequest, input GetSignalsRequest) (*mcp.CallToolResult, any, error) {
				signals, err := cfg.GetSignals(ctx, &input)
				if err != nil {
					result, out, e := errorToResult(err)
					return attachContext(result, input.Context), out, e
				}
				result, out, err := SignalsResponse(signals, sandbox)
				return attachContext(result, input.Context), out, err
			})
	}

	if cfg.ActivateSignal != nil {
		addSellerTool(server, idem, "activate_signal", "Activate a signal",
			func(ctx context.Context, req *mcp.CallToolRequest, input ActivateSignalRequest) (*mcp.CallToolResult, any, error) {
				deployments, err := cfg.ActivateSignal(ctx, &input)
				if err != nil {
					result, out, e := mutationErrorResult(idem, err)
					return attachContext(result, input.Context), out, e
				}
				result, out, err := ActivateSignalResponse(deployments, sandbox)
				return attachContext(result, input.Context), out, err
			})
	}

	// --- Collection tools ---

	if cfg.CreateCollectionList != nil {
		addSellerTool(server, idem, "create_collection_list", "Create a managed collection list",
			func(ctx context.Context, req *mcp.CallToolRequest, input CreateCollectionListRequest) (*mcp.CallToolResult, any, error) {
				result, err := cfg.CreateCollectionList(ctx, &input)
				if err != nil {
					result, out, e := mutationErrorResult(idem, err)
					return attachContext(result, input.Context), out, e
				}
				if result == nil || result.List == nil {
					result, out, e := errorToResult(NewError("INTERNAL_ERROR", ErrorOptions{Message: "handler returned nil result"}))
					return attachContext(result, input.Context), out, e
				}
				callResult, out, err := CreateCollectionListResponse(result.List, result.AuthToken)
				return attachContext(callResult, input.Context), out, err
			})
	}

	if cfg.GetCollectionList != nil {
		addSellerTool(server, idem, "get_collection_list", "Retrieve a collection list",
			func(ctx context.Context, req *mcp.CallToolRequest, input GetCollectionListRequest) (*mcp.CallToolResult, any, error) {
				result, err := cfg.GetCollectionList(ctx, &input)
				if err != nil {
					result, out, e := errorToResult(err)
					return attachContext(result, input.Context), out, e
				}
				if result == nil || result.List == nil {
					result, out, e := errorToResult(NewError("INTERNAL_ERROR", ErrorOptions{Message: "handler returned nil result"}))
					return attachContext(result, input.Context), out, e
				}
				callResult, out, err := GetCollectionListResponse(result.List, result.Collections, result.Pagination)
				return attachContext(callResult, input.Context), out, err
			})
	}

	if cfg.UpdateCollectionList != nil {
		addSellerTool(server, idem, "update_collection_list", "Update a collection list",
			func(ctx context.Context, req *mcp.CallToolRequest, input UpdateCollectionListRequest) (*mcp.CallToolResult, any, error) {
				list, err := cfg.UpdateCollectionList(ctx, &input)
				if err != nil {
					result, out, e := mutationErrorResult(idem, err)
					return attachContext(result, input.Context), out, e
				}
				if list == nil {
					result, out, e := errorToResult(NewError("INTERNAL_ERROR", ErrorOptions{Message: "handler returned nil result"}))
					return attachContext(result, input.Context), out, e
				}
				result, out, err := UpdateCollectionListResponse(list)
				return attachContext(result, input.Context), out, err
			})
	}

	if cfg.DeleteCollectionList != nil {
		addSellerTool(server, idem, "delete_collection_list", "Delete a collection list",
			func(ctx context.Context, req *mcp.CallToolRequest, input DeleteCollectionListRequest) (*mcp.CallToolResult, any, error) {
				err := cfg.DeleteCollectionList(ctx, &input)
				if err != nil {
					result, out, e := mutationErrorResult(idem, err)
					return attachContext(result, input.Context), out, e
				}
				result, out, err := DeleteCollectionListResponse(input.ListID)
				return attachContext(result, input.Context), out, err
			})
	}

	if cfg.ListCollectionLists != nil {
		addSellerTool(server, idem, "list_collection_lists", "List collection lists",
			func(ctx context.Context, req *mcp.CallToolRequest, input ListCollectionListsRequest) (*mcp.CallToolResult, any, error) {
				result, err := cfg.ListCollectionLists(ctx, &input)
				if err != nil {
					result, out, e := errorToResult(err)
					return attachContext(result, input.Context), out, e
				}
				if result == nil {
					result, out, e := errorToResult(NewError("INTERNAL_ERROR", ErrorOptions{Message: "handler returned nil result"}))
					return attachContext(result, input.Context), out, e
				}
				callResult, out, err := ListCollectionListsResponse(result.Lists, result.Pagination)
				return attachContext(callResult, input.Context), out, err
			})
	}
}

// addSellerTool registers a Register-managed tool, applying idempotency to
// mutating tools. Without a store, a present idempotency_key is still
// format-checked; a missing one is allowed.
func addSellerTool[In any](server *mcp.Server, store *idempotency.Store, name, description string, h func(context.Context, *mcp.CallToolRequest, In) (*mcp.CallToolResult, any, error)) {
	if mutatingTools[name] {
		h = WithIdempotency(store, h)
	}
	AddTool(server, name, description, h)
}

// mutationErrorResult converts a mutating Config handler's error. With a
// store, an outcome-unknown error is returned as a Go error so
// WithIdempotency keeps the key fenced and answers SERVICE_UNAVAILABLE;
// everything else, and every error without a store, is errorToResult.
func mutationErrorResult(store *idempotency.Store, err error) (*mcp.CallToolResult, any, error) {
	if store != nil && outcomeUnknown(err) {
		return nil, nil, err
	}
	return errorToResult(err)
}

// outcomeUnknown mirrors the TS SDK's mutating-handler classification: an
// untyped error, or a typed one whose recovery is transient, may follow a
// commit, so it cannot be released for blind re-execution. As in TS, a
// standard code's schema recovery (transientErrorCodes) takes precedence;
// otherwise an explicit ErrorOptions.Recovery of "transient", or the legacy
// "retry" that ErrorOptions still documents, marks the outcome unknown.
func outcomeUnknown(err error) bool {
	var he *handlerError
	if !errors.As(err, &he) {
		return true
	}
	if transientErrorCodes[he.code] {
		return true
	}
	return he.opts.Recovery == "transient" || he.opts.Recovery == "retry"
}

// transientErrorCodes are the codes error-code.json enumMetadata classifies
// as recovery: transient. TestTransientErrorCodesMatchSchema keeps it in sync.
var transientErrorCodes = map[string]bool{
	"RATE_LIMITED": true, "SERVICE_UNAVAILABLE": true, "CONFLICT": true,
	"IDEMPOTENCY_IN_FLIGHT": true, "CAMPAIGN_SUSPENDED": true,
	"GOVERNANCE_UNAVAILABLE": true, "STALE_RESPONSE": true,
	"SIGNED_RESPONSE_ENVELOPE_EXPIRED": true,
}

// Config declares which AdCP tools your agent supports. Set only the handlers
// you implement — unset handlers mean the tool isn't registered.
//
// Handlers can return adcp.NewError for typed AdCP errors, or plain errors
// (which become INTERNAL_ERROR).
type Config struct {
	// Sandbox marks all responses as sandbox/test data.
	Sandbox bool

	// IdempotencyReplayTTL is how long this agent retains a canonical response
	// for an idempotency_key. Required by AdCP 3.0 — sellers MUST declare their
	// replay window. Must be in [1h, 7d]; 24h is recommended. Register panics
	// if this is zero or outside the valid range.
	IdempotencyReplayTTL time.Duration

	// Idempotency deduplicates every mutating tool (create_media_buy,
	// sync_*, activate_signal, ...). Optional: without it the agent does not
	// deduplicate and advertises adcp.idempotency.supported: false. To
	// deduplicate, build it ONCE, outside the server factory you pass to
	// Serve — Serve creates a server per session, so a per-Register store
	// would not replay across sessions. Its TTL must equal
	// IdempotencyReplayTTL (Register panics on mismatch). Use idempotency.NewPgBackend for
	// multi-instance deployments. A store requires an authenticated
	// principal: keys are scoped per principal, supplied by WithBearerAuth
	// or by MCP receiving middleware (Server.AddReceivingMiddleware) via idempotency.WithPrincipal. Calls without one are refused
	// with SERVICE_UNAVAILABLE; the MCP session ID is never used as a scope.
	Idempotency *idempotency.Store

	// Capabilities, if set, declares the full typed capabilities response.
	// supported_protocols and adcp.idempotency are filled in automatically if
	// left empty. Use this to declare account / media_buy / signals / etc.
	// blocks. If nil, a minimal response with just adcp + supported_protocols
	// is built from the registered handlers.
	Capabilities *CapabilitiesData

	// ResolveAccount converts an AccountReference (brand + operator, or a bare
	// account_id) to your internal account object. Called automatically before
	// handlers that receive an account field. Return nil for unknown accounts
	// (SDK sends ACCOUNT_NOT_FOUND).
	//
	// The SDK validates a supplied reference against the pinned
	// core/account-ref.json schema before invoking the resolver, so exactly
	// one form is set on the reference the resolver receives: AccountID, or
	// Brand and Operator together. Brand is nil for an account_id reference,
	// so resolvers must branch on AccountID before dereferencing Brand. A
	// supplied reference that matches neither schema form (for example an
	// operator without a brand) is rejected with INVALID_REQUEST and never
	// reaches the resolver. An omitted account field — including a decoded
	// reference carrying no identifier — keeps the no-account path and does
	// not invoke the resolver either. Sandbox is a modifier of the
	// natural-key form only (the account_id arm of the schema allows no
	// additional properties, so account_id with sandbox is rejected above);
	// on that form it is passed through for the resolver to honor, not
	// treated as an identifier. Two decoded shapes are
	// deliberately indistinguishable from omission and take the same
	// no-account path: a supplied-but-empty reference ({}, or one carrying
	// only sandbox) and account_id: "" — the flattened Go struct cannot
	// tell them from an absent account field, so they are not rejected.
	// When no account is supplied, handlers run with a nil account
	// (public discovery) — that behavior is deliberate pending a
	// maintainer decision; sellers that require an account must enforce
	// that in their handlers.
	//
	// The authenticated caller is available via PrincipalFromContext(ctx).
	// You MUST check that this principal may act for ref; otherwise any
	// caller can name another tenant's brand/operator and act on it.
	ResolveAccount func(ctx context.Context, ref AccountReference) (any, error)

	// RequirePrincipal rejects every tool except get_adcp_capabilities with
	// AUTH_REQUIRED unless the request carries an authenticated principal
	// (see WithBearerAuth). Leave false only for public/sandbox agents.
	// Only principals from WithBearerAuth (bearer TokenInfo) are recognized:
	// adopters with their own auth middleware must set TokenInfo via go-sdk
	// auth, or leave this false and enforce auth themselves.
	// When true, declared media_buy and signals capability blocks advertise
	// anonymous_discovery: false, and an explicit true panics at Register.
	RequirePrincipal bool

	// RefuseNewerFields makes a tool call fail with UNSUPPORTED_FEATURE
	// (recovery: correctable) when the release it negotiates is below 3.3 and
	// the request carries a field that AdCP 3.3 adds and that a 3.2 seller
	// cannot ignore without committing to something else: targeting, filters,
	// constraints, webhook contracts, identities (class FieldRefused of
	// CheckRequestForVersion). The release is the one NegotiateADCPVersion
	// picks from the request's adcp_version or adcp_major_version and the
	// agent's supported_versions, so an agent that lists 3.3 is not affected.
	// Fields that only ask for extra response data are not refused. Off by
	// default: without it the handler receives every 3.3 field the request
	// carries, whatever release the request negotiated, as it always has.
	RefuseNewerFields bool

	// --- Media buy ---
	SyncAccounts    func(ctx context.Context, req *SyncAccountsRequest) ([]AccountResult, error)
	SyncGovernance  func(ctx context.Context, req *SyncGovernanceRequest) ([]GovernanceResult, error)
	GetProducts     func(ctx context.Context, acct any, req *GetProductsRequest) (*ProductsData, error)
	CreateMediaBuy  func(ctx context.Context, acct any, req *CreateMediaBuyRequest) (CreateMediaBuyResponse, error)
	GetMediaBuys    func(ctx context.Context, acct any, req *GetMediaBuysRequest) (*GetMediaBuysResponse, error)
	GetDelivery     func(ctx context.Context, acct any, req *GetMediaBuyDeliveryRequest) (*DeliveryData, error)
	RefineProposals RefineProposalsHandler
	// RefineProposalsPreflight runs after SDK validation and before any handler
	// mutation. Use it for authorization, source-state, and inventory checks.
	RefineProposalsPreflight func(ctx context.Context, acct any, req *RefineProposalsRequest) error
	// FinalizeProposalsAtomically wraps finalize batches in the adopter's
	// transaction primitive. The callback performs the configured handler; the
	// wrapper must commit only when it returns a valid complete batch.
	FinalizeProposalsAtomically func(ctx context.Context, acct any, req *RefineProposalsRequest, execute func() (*RefineProposalsData, error)) (*RefineProposalsData, error)

	// SyncAccountsAuthorizer, when set, runs before SyncAccounts with every
	// account entry and must return nil for the request to proceed. An
	// error is returned to the caller as the AdCP error it carries, and the
	// handler never runs, so no account is created or changed. It receives
	// the tool request so it can read per-request authentication from
	// req.Extra: in a stateful MCP session, ctx belongs to the session's
	// initialize request. EXPERIMENTAL: identity.GrantGate's
	// SyncAccountsAuthorizer evaluates AdCP 3.3 demand-side grants (DR-0025)
	// here.
	SyncAccountsAuthorizer func(ctx context.Context, req *mcp.CallToolRequest, accounts []AccountInput) error

	// --- Creative ---
	ListCreativeFormats func(ctx context.Context, req *ListCreativeFormatsRequest) ([]CreativeFormat, error)
	SyncCreatives       func(ctx context.Context, req *SyncCreativesRequest) ([]CreativeResult, error)

	// --- Signals ---
	GetSignals     func(ctx context.Context, req *GetSignalsRequest) ([]Signal, error)
	ActivateSignal func(ctx context.Context, req *ActivateSignalRequest) ([]Deployment, error)

	// --- Reporting ---
	SyncReportingStatus   func(ctx context.Context, req *SyncReportingStatusRequest) ([]ReportingStatusResult, error)
	SyncReportingReceipts func(ctx context.Context, req *SyncReportingReceiptsRequest) ([]ReportingReceiptResult, error)

	// --- Collection ---
	CreateCollectionList func(ctx context.Context, req *CreateCollectionListRequest) (*CreateCollectionListResult, error)
	GetCollectionList    func(ctx context.Context, req *GetCollectionListRequest) (*GetCollectionListResult, error)
	UpdateCollectionList func(ctx context.Context, req *UpdateCollectionListRequest) (*CollectionList, error)
	DeleteCollectionList func(ctx context.Context, req *DeleteCollectionListRequest) error
	ListCollectionLists  func(ctx context.Context, req *ListCollectionListsRequest) (*ListCollectionListsResult, error)
}

// RefineProposalsHandler applies commercial policy after SDK validation and
// preflight. It must treat source proposals as immutable and return successors.
type RefineProposalsHandler func(ctx context.Context, acct any, req *RefineProposalsRequest) (*RefineProposalsData, error)

// CreateCollectionListResult is the return type for Config.CreateCollectionList.
type CreateCollectionListResult struct {
	List      *CollectionList
	AuthToken string
}

// GetCollectionListResult is the return type for Config.GetCollectionList.
type GetCollectionListResult struct {
	List        *CollectionList
	Collections []ResolvedCollection
	Pagination  *PaginationResponse
}

// ListCollectionListsResult is the return type for Config.ListCollectionLists.
type ListCollectionListsResult struct {
	Lists      []CollectionList
	Pagination *PaginationResponse
}

// accountDomainPattern is the domain pattern the pinned schemas apply to
// both core/account-ref.json's operator and core/brand-ref.json's domain.
var accountDomainPattern = regexp.MustCompile(`^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*$`)

// brandIDPattern is the pattern core/brand-id.json applies to brand_id.
var brandIDPattern = regexp.MustCompile(`^[a-z0-9_]+$`)

// validAccountReference reports whether a supplied (identifier-bearing)
// AccountReference matches one of the two forms in the pinned
// core/account-ref.json schema: {account_id} alone, or the natural key
// {brand, operator} with a schema-valid brand domain and operator. It adds
// no rules of its own beyond the schema. The schema's oneOf arms are
// additionalProperties:false, so sandbox — a property of the natural-key
// arm only — may not accompany account_id, while on the natural-key form
// it stays a modifier passed through for the resolver to honor. When
// brand_id is present it must match core/brand-id.json. References
// carrying no identifier at all never reach this function; resolveAccount
// keeps them on the omitted-account path.
func validAccountReference(ref AccountReference) bool {
	if ref.AccountID != "" {
		// account_id form: nothing else may accompany it — no natural-key
		// fields, and no sandbox (the schema's account_id arm allows no
		// additional properties).
		return ref.Brand == nil && ref.Operator == "" && !ref.Sandbox
	}
	// Natural-key form: brand and operator are both required, and both
	// domains must match the schema pattern (brand-ref requires domain).
	if ref.Brand == nil || ref.Operator == "" {
		return false
	}
	if ref.Brand.BrandID != "" && !brandIDPattern.MatchString(ref.Brand.BrandID) {
		return false
	}
	return accountDomainPattern.MatchString(ref.Brand.Domain) &&
		accountDomainPattern.MatchString(ref.Operator)
}

func resolveAccount(ctx context.Context, resolver func(context.Context, AccountReference) (any, error), ref any) (any, *mcp.CallToolResult) {
	if resolver == nil {
		return nil, nil
	}
	var acctRef AccountReference
	switch v := ref.(type) {
	case AccountReference:
		acctRef = v
	case *AccountReference:
		if v == nil {
			return nil, nil
		}
		acctRef = *v
	default:
		// Account field present but not a recognized type — likely a schema change
		result, _, _ := Errorf("INTERNAL_ERROR", ErrorOptions{Message: "unexpected account reference type"})
		return nil, result
	}
	// An account_id-only reference still names an account: it must go to the
	// resolver so an unknown ID surfaces ACCOUNT_NOT_FOUND instead of
	// silently running with no account (public pricing).
	//
	// A decoded reference carrying no identifier at all — a supplied {}
	// or {sandbox: true}, or an account_id that decoded to "" — is
	// deliberately treated as an omitted account field here: the
	// flattened Go struct cannot distinguish it from omission, so it
	// takes the same no-account path and never reaches the resolver.
	// See the Config.ResolveAccount contract.
	if acctRef.Brand == nil && acctRef.Operator == "" && acctRef.AccountID == "" {
		return nil, nil
	}
	// A supplied reference must match one of the pinned schema's two forms
	// before it reaches the resolver: an operator-only reference would
	// otherwise arrive with a nil Brand and crash resolvers that dereference
	// it. See validAccountReference.
	if !validAccountReference(acctRef) {
		result, _, _ := Errorf("INVALID_REQUEST", ErrorOptions{
			Message:    "Invalid account reference.",
			Field:      "account",
			Suggestion: "Send either an account_id, or a brand and operator together.",
		})
		return nil, result
	}
	acct, err := resolver(ctx, acctRef)
	if err != nil {
		result, _, _ := errorToResult(err)
		return nil, result
	}
	if acct == nil {
		msg := "Account not found. Call sync_accounts first to register this brand and operator."
		suggestion := "Call sync_accounts with the brand and operator before making this request."
		if acctRef.AccountID != "" {
			// Per enums/error-code.json: for an account_id, the fix is to
			// verify the ID, not to re-register a brand/operator pair.
			msg = "Account not found."
			suggestion = "Verify the account_id via list_accounts, or contact the seller."
		}
		result, _, _ := Errorf("ACCOUNT_NOT_FOUND", ErrorOptions{
			Message:    msg,
			Field:      "account",
			Suggestion: suggestion,
		})
		return nil, result
	}
	return acct, nil
}

func stampCreateMediaBuyResult(result CreateMediaBuyResponse, sandbox bool, context any) CreateMediaBuyResponse {
	switch v := result.(type) {
	case *CreateMediaBuySuccess:
		if v.Sandbox == nil {
			v.Sandbox = Bool(sandbox)
		}
		v.Context = context
		return v
	case CreateMediaBuySuccess:
		if v.Sandbox == nil {
			v.Sandbox = Bool(sandbox)
		}
		v.Context = context
		return v
	case *CreateMediaBuySubmitted:
		v.Context = context
		return v
	case CreateMediaBuySubmitted:
		v.Context = context
		return v
	case *CreateMediaBuyError:
		v.Context = context
		return v
	case CreateMediaBuyError:
		v.Context = context
		return v
	}
	return result
}

// detectProtocols returns supported_protocols values inferred from the
// handlers the caller wired up. Only protocols in the 3.0 schema enum
// (media_buy, signals, governance, sponsored_intelligence, creative, brand)
// may be emitted. Collection tools are part of a 3.x extension, not a
// supported_protocols value, so collection handlers do not affect this list.
func detectProtocols(cfg Config) []string {
	var protocols []string
	if cfg.SyncAccounts != nil || cfg.GetProducts != nil || cfg.CreateMediaBuy != nil || cfg.GetMediaBuys != nil || cfg.GetDelivery != nil || cfg.RefineProposals != nil {
		protocols = append(protocols, "media_buy")
	}
	if cfg.SyncGovernance != nil {
		protocols = append(protocols, "governance")
	}
	if cfg.ListCreativeFormats != nil || cfg.SyncCreatives != nil {
		protocols = append(protocols, "creative")
	}
	if cfg.GetSignals != nil || cfg.ActivateSignal != nil {
		protocols = append(protocols, "signals")
	}
	return protocols
}

// idempotencyReplayTTLMin and Max mirror the 3.0 schema bounds on
// adcp.idempotency.replay_ttl_seconds.
const (
	idempotencyReplayTTLMin = 1 * time.Hour
	idempotencyReplayTTLMax = 7 * 24 * time.Hour
)

// applyAnonymousDiscovery keeps the 3.2 anonymous_discovery flags consistent
// with what Register enforces. RequirePrincipal rejects unauthenticated
// discovery, so a declared media_buy or signals block advertises false instead
// of leaving buyers to probe for AUTH_MISSING, and an explicit true panics.
// It also panics on media_buy true with account.required_for_products true,
// which the schema defines as inconsistent. Blocks are copied, never mutated
// in the caller's Config.
func applyAnonymousDiscovery(caps *CapabilitiesData, requirePrincipal bool) {
	if caps.MediaBuy != nil {
		mb := *caps.MediaBuy
		caps.MediaBuy = &mb
		mb.AnonymousDiscovery = resolveAnonymousDiscovery("media_buy", mb.AnonymousDiscovery, requirePrincipal)
		if mb.AnonymousDiscovery != nil && *mb.AnonymousDiscovery &&
			caps.Account != nil && caps.Account.RequiredForProducts != nil && *caps.Account.RequiredForProducts {
			panic("adcp.Register: Capabilities.MediaBuy.AnonymousDiscovery is true but Capabilities.Account.RequiredForProducts is true — an anonymous caller cannot select protected account context")
		}
	}
	if caps.Signals != nil {
		sig := *caps.Signals
		caps.Signals = &sig
		sig.AnonymousDiscovery = resolveAnonymousDiscovery("signals", sig.AnonymousDiscovery, requirePrincipal)
	}
}

func resolveAnonymousDiscovery(block string, declared *bool, requirePrincipal bool) *bool {
	if !requirePrincipal {
		return declared
	}
	if declared != nil && *declared {
		panic(fmt.Sprintf("adcp.Register: Capabilities %s.anonymous_discovery is true but Config.RequirePrincipal rejects unauthenticated discovery — set one or the other", block))
	}
	return Bool(false)
}

// buildCapabilities constructs the CapabilitiesData returned from
// get_adcp_capabilities. It panics if IdempotencyReplayTTL is missing or
// out of range, if the caller and Config disagree on the replay window, or if
// no supported_protocols can be determined — all are startup-time config bugs
// that fail the 3.0 capabilities schema.
func buildCapabilities(cfg Config) *CapabilitiesData {
	ttl := cfg.IdempotencyReplayTTL
	if ttl < idempotencyReplayTTLMin || ttl > idempotencyReplayTTLMax {
		panic(fmt.Sprintf("adcp.Register: Config.IdempotencyReplayTTL must be 1h–7d (got %s) — set it to 24*time.Hour; AdCP 3.0 requires sellers to declare adcp.idempotency.replay_ttl_seconds", ttl))
	}
	ttlSeconds := int(ttl.Seconds())

	var caps CapabilitiesData
	if cfg.Capabilities != nil {
		caps = *cfg.Capabilities
	}
	if caps.ADCP == nil {
		caps.ADCP = &ADCPVersion{MajorVersions: []int{3}}
	}
	if len(caps.ADCP.MajorVersions) == 0 {
		caps.ADCP.MajorVersions = []int{3}
	}
	if len(caps.ADCP.SupportedVersions) == 0 {
		caps.ADCP.SupportedVersions = SupportedADCPVersions()
	}
	if caps.AdcpVersion == "" {
		if version, ok := NegotiateADCPVersion("", 0, caps.ADCP.SupportedVersions); ok {
			caps.AdcpVersion = version
		}
	}
	if caps.AdcpMajorVersion == 0 {
		if major, ok := MajorFromADCPVersion(caps.AdcpVersion); ok {
			caps.AdcpMajorVersion = major
		}
	}
	if existing := caps.ADCP.Idempotency.ReplayTTLSeconds; existing != 0 && existing != ttlSeconds {
		panic(fmt.Sprintf("adcp.Register: Config.IdempotencyReplayTTL (%ds) conflicts with Capabilities.ADCP.Idempotency.ReplayTTLSeconds (%ds) — set one or the other, not both", ttlSeconds, existing))
	}
	if cfg.Idempotency == nil {
		// No store = no replay; a preset cannot claim support the SDK can't honor.
		caps.ADCP.Idempotency = IdempotencyCaps{Supported: false}
	} else {
		caps.ADCP.Idempotency = IdempotencyCaps{Supported: true, ReplayTTLSeconds: ttlSeconds}
	}

	applyAnonymousDiscovery(&caps, cfg.RequirePrincipal)

	if len(caps.SupportedProtocols) == 0 {
		caps.SupportedProtocols = detectProtocols(cfg)
	}
	if len(caps.SupportedProtocols) == 0 {
		panic("adcp.Register: no supported_protocols — wire at least one handler (e.g. GetProducts) or set Capabilities.SupportedProtocols; AdCP 3.0 requires minItems: 1")
	}
	return &caps
}

func capabilitiesForVersion(base *CapabilitiesData, requestedVersion string, requestedMajor int) (*CapabilitiesData, bool) {
	if base == nil || base.ADCP == nil {
		return nil, false
	}
	servedVersion, ok := NegotiateADCPVersion(requestedVersion, requestedMajor, base.ADCP.SupportedVersions)
	if !ok {
		return nil, false
	}
	major, ok := MajorFromADCPVersion(servedVersion)
	if !ok {
		return nil, false
	}

	caps := *base
	adcpCaps := *base.ADCP
	adcpCaps.MajorVersions = append([]int(nil), base.ADCP.MajorVersions...)
	adcpCaps.SupportedVersions = append([]string(nil), base.ADCP.SupportedVersions...)
	caps.ADCP = &adcpCaps
	caps.SupportedProtocols = append([]string(nil), base.SupportedProtocols...)
	caps.AdcpVersion = servedVersion
	caps.AdcpMajorVersion = major
	return &caps, true
}

func filterCapabilitiesByProtocols(base *CapabilitiesData, protocols []string) (*CapabilitiesData, bool) {
	if base == nil || len(protocols) == 0 {
		return base, true
	}

	requested := make(map[string]bool, len(protocols))
	for _, protocol := range protocols {
		requested[protocol] = true
	}

	filtered := *base
	filtered.SupportedProtocols = make([]string, 0, len(base.SupportedProtocols))
	for _, protocol := range base.SupportedProtocols {
		if requested[protocol] {
			filtered.SupportedProtocols = append(filtered.SupportedProtocols, protocol)
		}
	}
	if len(filtered.SupportedProtocols) == 0 {
		return nil, false
	}

	filtered.Account = nil
	filtered.MediaBuy = nil
	filtered.Signals = nil
	filtered.Governance = nil
	filtered.SponsoredIntelligence = nil
	filtered.Brand = nil
	filtered.Creative = nil
	filtered.Measurement = nil
	filtered.WholesaleFeedVersioning = nil
	filtered.WholesaleFeedWebhooks = nil

	for _, protocol := range filtered.SupportedProtocols {
		switch protocol {
		case "media_buy":
			filtered.Account = base.Account
			filtered.MediaBuy = base.MediaBuy
			filtered.WholesaleFeedVersioning = base.WholesaleFeedVersioning
			filtered.WholesaleFeedWebhooks = base.WholesaleFeedWebhooks
		case "signals":
			filtered.Signals = base.Signals
			filtered.WholesaleFeedVersioning = base.WholesaleFeedVersioning
			filtered.WholesaleFeedWebhooks = base.WholesaleFeedWebhooks
		case "governance":
			filtered.Governance = base.Governance
		case "sponsored_intelligence":
			filtered.SponsoredIntelligence = base.SponsoredIntelligence
		case "brand":
			filtered.Brand = base.Brand
		case "creative":
			filtered.Creative = base.Creative
		case "measurement":
			filtered.Measurement = base.Measurement
		}
	}

	return &filtered, true
}
