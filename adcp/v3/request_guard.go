package adcp

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"reflect"
	"sort"
	"strings"
	"sync"

	"github.com/modelcontextprotocol/go-sdk/mcp"
)

// This file is the guard for the request fields AdCP 3.3 adds.
//
// adcp/v3 has the 3.3 types and still negotiates 3.2, so a caller can set a 3.3
// field on a request for a 3.2 counterpart, and a seller serving a 3.2 pin can
// receive one. A 3.2 peer does not know the field and ignores it, and a seller
// built on Register hands the decoded field to its handler whatever release
// the request negotiated. Ignoring a field is safe
// when the field only asks for more response data, and not when it
// narrows targeting, sets a constraint or names an identity: the peer commits
// to something else than the sender asked for. docs/reference/versioning.mdx
// (AdCP, "What can change in a release", rule 4) puts it so: a minor never adds
// a field to a mutating request if an older seller that ignores it would commit
// to something different; such a field waits for the next major or ships behind
// a capability the seller declares, and buyers MUST NOT send it to a seller
// that does not declare that capability.
//
// The guard is opt-in and changes nothing by default:
//
//   - CheckRequestForVersion and DroppedFieldsForVersion tell a buyer what a
//     request carries that a 3.2 peer cannot see. They are plain functions; the
//     SDK never calls them on its own.
//   - Config.RefuseNewerFields makes Register refuse such a request on the
//     seller side, with UNSUPPORTED_FEATURE, when the release it negotiates is
//     below 3.3.
//
// requestGuardFields (request_guard_gen.go) lists the properties; each is
// classed in schemas/request_guard.py. The table covers properties the AdCP
// 3.3 tool request schemas add to AdCP 3.2.2. It does not cover enum values or
// union arms that 3.3 adds, tools a 3.2 peer lacks, or releases before 3.2.

// FieldClass says what a counterpart on an older release does with a request
// field it does not know.
type FieldClass string

const (
	// FieldDroppable fields can be ignored without changing the request's
	// result: they ask for extra response data, or label what the rest of the
	// request already says.
	FieldDroppable FieldClass = "droppable"
	// FieldRefused fields change what the request does when ignored: they
	// narrow or widen targeting, a filter, a constraint, a budget, delivery or
	// a webhook contract, or name an identity or a relationship.
	FieldRefused FieldClass = "refused"
)

type requestGuardField struct {
	class FieldClass
	key   string
}

// VersionedField is a request field a counterpart on an older release does not
// know.
type VersionedField struct {
	// Path is the field's JSON path in the request ("[]" is an array element,
	// "{}" a map value), for example "packages[].targeting_overlay.collection_lists".
	Path   string
	Class  FieldClass
	Reason string
}

var (
	// ErrFieldNotInVersion is wrapped by the error CheckRequestForVersion
	// returns for a request that carries refused fields.
	ErrFieldNotInVersion = errors.New("adcp: request field not defined in the AdCP release")
	// ErrUnknownADCPVersion is returned for a version string that is not an
	// AdCP release.
	ErrUnknownADCPVersion = errors.New("adcp: unknown AdCP version")
	// ErrUnknownRequestType is returned for a value that is not a generated
	// AdCP tool request.
	ErrUnknownRequestType = errors.New("adcp: not an AdCP tool request")
)

// FieldNotInVersionError lists the refused fields of a request.
type FieldNotInVersionError struct {
	// Version is the release the request was checked against.
	Version string
	// Fields are the set fields the release does not define, refused class
	// only, sorted by path.
	Fields []VersionedField
}

func (e *FieldNotInVersionError) Error() string {
	parts := make([]string, len(e.Fields))
	for i, f := range e.Fields {
		parts[i] = f.Path
		if f.Reason != "" {
			parts[i] += " (" + f.Reason + ")"
		}
	}
	return fmt.Sprintf("%v: AdCP %s does not define %s", ErrFieldNotInVersion, e.Version, strings.Join(parts, "; "))
}

// Unwrap makes errors.Is(err, ErrFieldNotInVersion) true.
func (e *FieldNotInVersionError) Unwrap() error { return ErrFieldNotInVersion }

// CheckRequestForVersion returns an error that wraps ErrFieldNotInVersion when
// req carries a field of class FieldRefused that AdCP release version does not
// define, and lists every such field by JSON path (see FieldNotInVersionError).
// Call it before sending a request to a counterpart that speaks version.
//
// For version 3.3 and later it returns nil. Fields of class FieldDroppable are
// not errors; DroppedFieldsForVersion reports them. A field counts as set when
// it would appear in the request's JSON, so zero values the encoder omits are
// not set, and an explicit null or false on a pointer field is.
//
// req is a generated tool request such as *CreateMediaBuyRequest, any other
// value returns ErrUnknownRequestType, and an unknown version returns
// ErrUnknownADCPVersion. The table covers the properties AdCP 3.3 adds to AdCP
// 3.2.2; older releases lack more, which it does not list.
func CheckRequestForVersion(req any, version string) error {
	fields, normalized, err := requestFieldsNotInVersion(req, version)
	if err != nil {
		return err
	}
	var refused []VersionedField
	for _, f := range fields {
		if f.Class == FieldRefused {
			refused = append(refused, f)
		}
	}
	if len(refused) == 0 {
		return nil
	}
	return &FieldNotInVersionError{Version: normalized, Fields: refused}
}

// DroppedFieldsForVersion lists the set fields of class FieldDroppable that
// AdCP release version does not define: a counterpart on that release never
// sees them, and the request still means the same. A caller that translates
// requests for an older release reports them to its own user or log. For
// version 3.3 and later it returns nil. Arguments and errors are those of
// CheckRequestForVersion.
func DroppedFieldsForVersion(req any, version string) ([]VersionedField, error) {
	fields, _, err := requestFieldsNotInVersion(req, version)
	if err != nil {
		return nil, err
	}
	var dropped []VersionedField
	for _, f := range fields {
		if f.Class == FieldDroppable {
			dropped = append(dropped, f)
		}
	}
	return dropped, nil
}

func requestFieldsNotInVersion(req any, version string) ([]VersionedField, string, error) {
	release, ok := parseADCPRelease(version)
	if !ok {
		return nil, "", fmt.Errorf("%w: %q", ErrUnknownADCPVersion, version)
	}
	if !releaseLacks33Fields(release) {
		return nil, release.version, nil
	}
	rt := reflect.TypeOf(req)
	for rt != nil && rt.Kind() == reflect.Pointer {
		rt = rt.Elem()
	}
	tool, ok := requestGuardTools[rt]
	if !ok {
		return nil, "", fmt.Errorf("%w: %T", ErrUnknownRequestType, req)
	}
	if len(requestGuardFields[tool]) == 0 {
		return nil, release.version, nil
	}
	body, err := json.Marshal(req)
	if err != nil {
		return nil, "", fmt.Errorf("adcp: encode %T: %w", req, err)
	}
	var tree any
	if err := json.Unmarshal(body, &tree); err != nil {
		return nil, "", fmt.Errorf("adcp: decode %T: %w", req, err)
	}
	return scanRequestFields(tool, tree), release.version, nil
}

// releaseLacks33Fields reports whether a counterpart on release does not define
// the fields AdCP 3.3 adds. A 3.3 pre-release counts as 3.3.
func releaseLacks33Fields(release adcpRelease) bool {
	return release.major < 3 || (release.major == 3 && release.minor < 3)
}

var (
	requestGuardPrefixOnce sync.Once
	requestGuardPrefixes   map[string]map[string]bool
)

// requestGuardPathPrefixes returns, per tool, every prefix of a table path that
// ends at a step boundary, so the walk descends only where a listed field can
// sit.
func requestGuardPathPrefixes() map[string]map[string]bool {
	requestGuardPrefixOnce.Do(func() {
		requestGuardPrefixes = make(map[string]map[string]bool, len(requestGuardFields))
		for tool, fields := range requestGuardFields {
			prefixes := map[string]bool{}
			for path := range fields {
				for i := 0; i < len(path); i++ {
					switch {
					case path[i] == '.':
						prefixes[path[:i]] = true
					case path[i] == ']' || path[i] == '}':
						prefixes[path[:i+1]] = true
					case i+1 < len(path) && (path[i+1] == '[' || path[i+1] == '{'):
						prefixes[path[:i+1]] = true
					}
				}
			}
			requestGuardPrefixes[tool] = prefixes
		}
	})
	return requestGuardPrefixes
}

// scanRequestFields walks a decoded request and returns the set fields the
// table lists for tool.
func scanRequestFields(tool string, tree any) []VersionedField {
	table := requestGuardFields[tool]
	if len(table) == 0 {
		return nil
	}
	prefixes := requestGuardPathPrefixes()[tool]
	var found []VersionedField
	var walk func(node any, path string)
	visit := func(candidate string, value any) {
		if field, ok := table[candidate]; ok {
			found = append(found, VersionedField{Path: candidate, Class: field.class, Reason: requestGuardReasons[field.key]})
			return
		}
		if prefixes[candidate] {
			walk(value, candidate)
		}
	}
	walk = func(node any, path string) {
		switch v := node.(type) {
		case map[string]any:
			for key, value := range v {
				declared := key
				if path != "" {
					declared = path + "." + key
				}
				visit(declared, value)
				// A map value: its key is not a property name.
				visit(path+"{}", value)
			}
		case []any:
			for _, value := range v {
				visit(path+"[]", value)
			}
		}
	}
	walk(tree, "")
	// A path found through several elements or keys is one finding.
	sort.Slice(found, func(i, j int) bool { return found[i].Path < found[j].Path })
	out := found[:0]
	for _, f := range found {
		if len(out) == 0 || out[len(out)-1].Path != f.Path {
			out = append(out, f)
		}
	}
	return out
}

// refuseNewerFields is the receiving middleware behind Config.RefuseNewerFields.
func refuseNewerFields(supported []string) mcp.Middleware {
	return func(next mcp.MethodHandler) mcp.MethodHandler {
		return func(ctx context.Context, method string, req mcp.Request) (mcp.Result, error) {
			if method != "tools/call" {
				return next(ctx, method, req)
			}
			params, ok := req.GetParams().(*mcp.CallToolParamsRaw)
			if !ok || len(requestGuardFields[params.Name]) == 0 || len(params.Arguments) == 0 {
				return next(ctx, method, req)
			}
			var args map[string]any
			dec := json.NewDecoder(bytes.NewReader(params.Arguments))
			if err := dec.Decode(&args); err != nil {
				// The tool reports the malformed input.
				return next(ctx, method, req)
			}
			version, _ := args["adcp_version"].(string)
			major, _ := args["adcp_major_version"].(float64)
			served, ok := NegotiateADCPVersion(version, int(major), supported)
			if !ok {
				return next(ctx, method, req)
			}
			release, ok := parseADCPRelease(served)
			if !ok || !releaseLacks33Fields(release) {
				return next(ctx, method, req)
			}
			var refused []string
			for _, f := range scanRequestFields(params.Name, args) {
				if f.Class == FieldRefused {
					refused = append(refused, f.Path)
				}
			}
			if len(refused) == 0 {
				return next(ctx, method, req)
			}
			details := map[string]any{
				"unsupported_fields": refused,
				"adcp_version":       served,
				"supported_versions": supported,
			}
			if dimension := targetingDimension(refused[0]); dimension != "" {
				details["unsupported_dimension"] = dimension
			}
			result, _, _ := Errorf("UNSUPPORTED_FEATURE", ErrorOptions{
				Message:    fmt.Sprintf("This seller serves AdCP %s, which does not define: %s", served, strings.Join(refused, ", ")),
				Recovery:   "correctable",
				Field:      refused[0],
				Suggestion: "Remove the listed fields, or call get_adcp_capabilities and pin a release in supported_versions that defines them.",
				Details:    details,
			})
			return result, nil
		}
	}
}

// targetingDimension returns the targeting dimension a path names, for the
// error-details/unsupported-targeting-dimension.json shape.
func targetingDimension(path string) string {
	_, rest, ok := strings.Cut(path, "targeting_overlay.")
	if !ok {
		return ""
	}
	name, _, _ := strings.Cut(rest, ".")
	name, _, _ = strings.Cut(name, "[")
	return name
}
