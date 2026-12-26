package signing

import (
	"encoding/json"
	"net/http"
	"os"
	"strings"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

// protocolMethodKnownGaps names exact_match_cases ids (and declared method
// names) the verifier does not satisfy. A listed case is asserted to still
// diverge.
var protocolMethodKnownGaps = map[string]string{}

// verifyUnsignedProtocolMethod sends an unsigned JSON-RPC request naming
// wireMethod to a verifier that requires signatures for declared.
func verifyUnsignedProtocolMethod(t *testing.T, declared []string, wireMethod string) VerifyResult {
	t.Helper()
	body, err := json.Marshal(map[string]any{"jsonrpc": "2.0", "id": 1, "method": wireMethod})
	require.NoError(t, err)
	req, err := http.NewRequest(http.MethodPost, "https://seller.example.com/a2a/jsonrpc", strings.NewReader(string(body)))
	require.NoError(t, err)
	req.Header.Set("Content-Type", "application/json")
	return VerifyRequest(req, VerifyOptions{
		ProtocolMethodsRequiredFor: declared,
		Resolver:                   NewStaticJWKSResolver(),
		Replay:                     NewMemoryReplayStore(0),
	})
}

// TestProtocolMethodNameVectors runs protocol-method-names.json against
// ProtocolMethodsRequiredFor. The SDK has no declaration-grammar validator,
// so invalid_declarations are only counted.
func TestProtocolMethodNameVectors(t *testing.T) {
	data, err := os.ReadFile("testdata/request-signing/protocol-method-names.json")
	require.NoError(t, err)
	var file struct {
		Valid []struct {
			Family  string   `json:"family"`
			Methods []string `json:"methods"`
		} `json:"valid_declarations"`
		Invalid []string `json:"invalid_declarations"`
		Exact   []struct {
			ID       string   `json:"id"`
			Declared []string `json:"declared_methods"`
			Wire     string   `json:"wire_method"`
			Matches  bool     `json:"matches"`
		} `json:"exact_match_cases"`
	}
	require.NoError(t, json.Unmarshal(data, &file))
	var valid []string
	for _, family := range file.Valid {
		valid = append(valid, family.Methods...)
	}
	require.Len(t, valid, 21, "valid declaration count changed; review the new names")
	require.Len(t, file.Invalid, 7, "invalid declaration count changed; review the new names")
	require.Len(t, file.Exact, 8, "exact-match case count changed; review the new cases and the known-gap list")

	seen := make(map[string]bool)
	check := func(t *testing.T, id string, declared []string, wire string, matches bool) {
		t.Helper()
		res := verifyUnsignedProtocolMethod(t, declared, wire)
		want := StatusUnsigned
		if matches {
			want = StatusRejected
		}
		if reason, isGap := protocolMethodKnownGaps[id]; isGap {
			seen[id] = true
			assert.NotEqual(t, want, res.Status, "gap %q (%s) appears fixed; remove it from protocolMethodKnownGaps", id, reason)
			return
		}
		require.Equal(t, want, res.Status)
		if matches {
			assert.Equal(t, CodeRequired, res.Error.Code)
		}
	}
	for _, name := range valid {
		t.Run("valid/"+name, func(t *testing.T) {
			check(t, name, []string{name}, name, true)
		})
	}
	for _, tc := range file.Exact {
		t.Run("exact/"+tc.ID, func(t *testing.T) {
			check(t, tc.ID, tc.Declared, tc.Wire, tc.Matches)
		})
	}
	for id := range protocolMethodKnownGaps {
		assert.True(t, seen[id], "known-gap entry %q no longer names a vector case; remove it", id)
	}
}
