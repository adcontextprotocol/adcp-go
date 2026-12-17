package adcp

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"log/slog"
	"time"

	"github.com/adcontextprotocol/adcp-go/adcp/v3/idempotency"
	"github.com/modelcontextprotocol/go-sdk/mcp"
)

// mutatingTools lists every AdCP task whose request schema requires
// idempotency_key. TestMutatingToolsMatchSchemas keeps it in sync with the
// bundle. Register wraps these with WithIdempotency automatically.
var mutatingTools = map[string]bool{
	"accept_proposal": true, "acquire_rights": true, "activate_signal": true,
	"build_creative": true, "buy_products": true, "calibrate_content": true,
	"control_media_buy": true, "create_collection_list": true,
	"create_content_standards": true, "create_media_buy": true,
	"create_property_list": true, "creative_approval": true,
	"decline_proposals": true, "delete_collection_list": true,
	"delete_property_list": true, "log_event": true,
	"provide_performance_feedback": true, "refine_proposals": true,
	"report_media_buy_issue": true, "report_plan_adjustment": true,
	"report_plan_outcome": true, "report_usage": true,
	"request_account": true, "request_proposals": true,
	"si_initiate_session": true, "si_send_message": true,
	"sync_accounts": true, "sync_agent_notification_configs": true,
	"sync_audiences": true, "sync_catalogs": true, "sync_creatives": true,
	"sync_event_sources": true, "sync_governance": true, "sync_plans": true,
	"sync_principal": true, "sync_reporting_receipts": true,
	"sync_reporting_status": true, "update_collection_list": true,
	"update_content_standards": true, "update_media_buy": true,
	"update_property_list": true, "update_rights": true,
}

// errNotCached carries a tool-level error result out of Store.Wrap without
// caching it, so a retry with the same key re-executes.
var errNotCached = errors.New("adcp: error result is not cached")

// WithIdempotency wraps a mutating AddTool handler with AdCP replay
// semantics: a repeated idempotency_key with the same payload returns the
// cached response with replayed=true; a different payload returns
// IDEMPOTENCY_CONFLICT; a concurrent duplicate returns IDEMPOTENCY_IN_FLIGHT.
// Error results are never cached and release the key for an exact retry. A
// handler Go error means the outcome is unknown: it becomes
// SERVICE_UNAVAILABLE (without the error text) and the key stays fenced
// (IDEMPOTENCY_IN_FLIGHT) until reconciled; the cause is logged with slog,
// never sent. Fencing needs a ClaimBackend (MemoryBackend, PgBackend): a
// custom Backend that is not one keeps no claim, so a retry re-executes. A
// handler Go error on a call without a key (KeyRequired false) is also
// SERVICE_UNAVAILABLE, with nothing to fence. Register returns a Config
// handler's untyped or transient typed error from a mutating tool as a Go
// error so it fences too. With a nil store nothing is
// deduplicated, but a present malformed idempotency_key is still rejected.
//
// A store requires an authenticated principal: keys are scoped to the
// principal in ctx, supplied by WithBearerAuth or injected by MCP receiving middleware
// (Server.AddReceivingMiddleware) with idempotency.WithPrincipal; HTTP middleware
// is not enough, since go-sdk binds a session to its initialize request's ctx. The MCP transport session ID is never used (a
// stateless transport accepts a client-chosen one). Without a principal the
// call is refused with SERVICE_UNAVAILABLE and the handler does not run.
//
// Checks run in this order: a malformed idempotency_key, then a missing one
// (when the store requires keys), is INVALID_REQUEST; a missing optional key
// runs the handler uncached; only then is the principal resolved.
//
// Register applies this to every mutating tool. Use it directly for tools
// you add with AddTool:
//
//	adcp.AddTool(server, "update_media_buy", "Update a media buy",
//	    adcp.WithIdempotency(store, updateMediaBuy))
func WithIdempotency[In any](store *idempotency.Store, handler func(context.Context, *mcp.CallToolRequest, In) (*mcp.CallToolResult, any, error)) func(context.Context, *mcp.CallToolRequest, In) (*mcp.CallToolResult, any, error) {
	if store == nil {
		return withKeyFormatCheck(handler)
	}
	return func(ctx context.Context, req *mcp.CallToolRequest, input In) (*mcp.CallToolResult, any, error) {
		raw := []byte(req.Params.Arguments)
		if len(raw) == 0 {
			raw = []byte("{}")
		}
		var args map[string]json.RawMessage
		if err := json.Unmarshal(raw, &args); err != nil || args == nil {
			return Errorf("INVALID_REQUEST", ErrorOptions{Message: "Tool arguments must be a JSON object", Recovery: "correctable"})
		}
		if _, ok := args[toolHashField]; ok {
			return Errorf("INVALID_REQUEST", ErrorOptions{Message: toolHashField + " is a reserved field", Recovery: "correctable", Field: toolHashField})
		}
		present, err := checkKey(args)
		if err != nil {
			return idempotencyErrorResult(err)
		}
		if !present {
			if store.KeyRequired() {
				return Errorf("INVALID_REQUEST", ErrorOptions{Message: "idempotency_key is required on state-changing requests", Recovery: "correctable", Field: "idempotency_key"})
			}
			// No claim to fence, but the outcome is still unknown; keep the
			// handler's error text off the wire.
			result, out, err := handler(ctx, req, input)
			if err != nil {
				slog.ErrorContext(ctx, "adcp: handler outcome unknown", "tool", req.Params.Name, "error", err)
				return serviceUnavailable(outcomeUnknownMsg)
			}
			return result, out, nil
		}
		hashed, err := bindToolName(args, req.Params.Name)
		if err != nil {
			return Errorf("INVALID_REQUEST", ErrorOptions{Message: "Tool arguments must be a JSON object", Recovery: "correctable"})
		}
		if idempotency.PrincipalFromContext(ctx) == "" {
			return serviceUnavailable("Idempotency principal could not be resolved; authenticate callers (e.g. bearer auth) before enabling idempotency.")
		}

		var fresh *mcp.CallToolResult
		var freshOut any
		var handlerErr error
		res, err := store.Wrap(func(ctx context.Context, _ []byte) ([]byte, error) {
			result, out, err := handler(ctx, req, input)
			if err != nil {
				handlerErr = err
				return nil, fmt.Errorf("%w: %w", idempotency.ErrOutcomeUnknown, err)
			}
			fresh, freshOut = result, out
			if result == nil || result.IsError {
				return nil, errNotCached
			}
			structured := result.StructuredContent
			if structured == nil {
				structured = jsonRoundTrip(out)
			}
			return json.Marshal(structured)
		})(ctx, hashed)
		var key string
		_ = json.Unmarshal(args["idempotency_key"], &key)
		logFailure := func(msg string) {
			slog.ErrorContext(ctx, msg, "tool", req.Params.Name, "key", idempotency.LogKey(key), "error", err)
		}
		switch {
		case errors.Is(err, idempotency.ErrReleaseFailed):
			logFailure("adcp: idempotency claim release failed")
			// The key is stuck behind its claim; even a handler error is
			// reported as transient so the buyer reconciles before retrying.
			return serviceUnavailable("The idempotency claim could not be released. Reconcile by natural key before retrying.")
		case errors.Is(err, idempotency.ErrRecordFailed):
			logFailure("adcp: idempotency response record failed")
			return serviceUnavailable("The response could not be recorded in the idempotency store. Reconcile by natural key before retrying.")
		case errors.Is(err, idempotency.ErrClaimLost):
			logFailure("adcp: idempotency claim lost")
			return serviceUnavailable("The request lost its idempotency claim before its response could be recorded. Retry safely.")
		case errors.Is(err, errNotCached):
			return fresh, freshOut, nil
		case handlerErr != nil:
			// The handler may have committed; its claim stays fenced.
			slog.ErrorContext(ctx, "adcp: handler outcome unknown; idempotency key fenced", "tool", req.Params.Name, "key", idempotency.LogKey(key), "error", handlerErr)
			return serviceUnavailable(outcomeUnknownMsg)
		case err != nil:
			return idempotencyErrorResult(err)
		case !res.Replayed:
			return fresh, freshOut, nil
		}

		var data map[string]any
		if err := json.Unmarshal(res.Response, &data); err != nil {
			return Errorf("INTERNAL_ERROR", ErrorOptions{Message: "cached response is not a JSON object"})
		}
		data["replayed"] = true
		delete(data, "context")
		return attachContext(buildResult("Replayed cached response", data), requestContext(raw)), data, nil
	}
}

const outcomeUnknownMsg = "The request outcome is unknown. Reconcile by natural key before retrying."

// toolHashField is a reserved top-level field WithIdempotency adds to the
// payload it hashes (never to the handler input or the response), so the same
// key and arguments on two different tools conflict instead of replaying the
// other tool's response. Arguments that already carry it are rejected.
const toolHashField = "$adcp_tool"

// bindToolName returns args with the tool name added under toolHashField.
// It copies args so the caller's map is unchanged.
func bindToolName(args map[string]json.RawMessage, tool string) ([]byte, error) {
	name, err := json.Marshal(tool)
	if err != nil {
		return nil, err
	}
	m := make(map[string]json.RawMessage, len(args)+1)
	for k, v := range args {
		m[k] = v
	}
	m[toolHashField] = name
	return json.Marshal(m)
}

// checkKey reports whether args carries idempotency_key and, if so, whether
// it is well formed.
func checkKey(args map[string]json.RawMessage) (present bool, err error) {
	raw, ok := args["idempotency_key"]
	if !ok {
		return false, nil
	}
	var key string
	if err := json.Unmarshal(raw, &key); err != nil {
		return true, &idempotency.InvalidKeyError{Reason: "not a string"}
	}
	return true, idempotency.Validate(key)
}

// withKeyFormatCheck rejects a present but malformed idempotency_key when
// there is no store, so buyers learn of bad keys before relying on them.
func withKeyFormatCheck[In any](handler func(context.Context, *mcp.CallToolRequest, In) (*mcp.CallToolResult, any, error)) func(context.Context, *mcp.CallToolRequest, In) (*mcp.CallToolResult, any, error) {
	return func(ctx context.Context, req *mcp.CallToolRequest, input In) (*mcp.CallToolResult, any, error) {
		var args map[string]json.RawMessage
		_ = json.Unmarshal(req.Params.Arguments, &args)
		if _, err := checkKey(args); err != nil {
			return idempotencyErrorResult(err)
		}
		return handler(ctx, req, input)
	}
}

// requestContext returns the caller's context object so replays echo the
// current request's context, not the one cached with the first response.
func requestContext(raw []byte) any {
	var env struct {
		Context any `json:"context"`
	}
	_ = json.Unmarshal(raw, &env)
	return env.Context
}

// serviceUnavailable is a transient AdCP error that never carries backend
// error text or the idempotency key.
func serviceUnavailable(msg string) (*mcp.CallToolResult, any, error) {
	return Errorf("SERVICE_UNAVAILABLE", ErrorOptions{Message: msg, Recovery: "transient"})
}

// idempotencyErrorResult maps idempotency store errors onto AdCP error
// results. Anything unrecognized is a store failure (backend, scope or hash)
// and becomes SERVICE_UNAVAILABLE without its raw text.
func idempotencyErrorResult(err error) (*mcp.CallToolResult, any, error) {
	var (
		inFlight *idempotency.InFlightError
		conflict *idempotency.ConflictError
		expired  *idempotency.ExpiredError
		missing  *idempotency.MissingKeyError
		invalid  *idempotency.InvalidKeyError
	)
	switch {
	case errors.As(err, &inFlight):
		return Errorf(idempotency.CodeIdempotencyInFlight, ErrorOptions{
			Message:    "A request with this idempotency_key is still being processed",
			Recovery:   "transient",
			RetryAfter: int(inFlight.RetryAfter / time.Second),
			Suggestion: "Retry after retry_after seconds with the SAME idempotency_key.",
		})
	case errors.As(err, &conflict):
		return Errorf(idempotency.CodeIdempotencyConflict, ErrorOptions{
			Message:    "idempotency_key was already used with a different payload",
			Recovery:   "correctable",
			Field:      "idempotency_key",
			Suggestion: "Resend the original payload, or use a new idempotency_key for a new request.",
		})
	case errors.As(err, &expired):
		return Errorf(idempotency.CodeIdempotencyExpired, ErrorOptions{
			Message:    "idempotency_key is past the seller's replay window",
			Recovery:   "correctable",
			Field:      "idempotency_key",
			Suggestion: "Check whether the original request took effect before retrying with a new idempotency_key.",
		})
	case errors.As(err, &missing), errors.As(err, &invalid):
		return Errorf("INVALID_REQUEST", ErrorOptions{Message: err.Error(), Recovery: "correctable", Field: "idempotency_key"})
	}
	return serviceUnavailable("Idempotency check failed")
}
