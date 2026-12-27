package signing

import (
	"bytes"
	"crypto/ed25519"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"slices"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

// bodyIntegrityCase is one row of body-integrity-policy.json: verifier facts
// and the action they must produce.
type bodyIntegrityCase struct {
	ID                 string `json:"id"`
	EndpointProfile    string `json:"endpoint_profile"`
	Mode               string `json:"mode"`
	BodyADCPVersion    string `json:"request_body_adcp_version"`
	HeaderState        string `json:"signature_header_state"`
	HasBody            bool   `json:"has_body"`
	SignaturePresent   bool   `json:"signature_present"`
	CoversDigest       *bool  `json:"covers_content_digest"`
	DigestMatches      *bool  `json:"digest_matches_body"`
	SignatureValid     *bool  `json:"cryptographic_signature_valid"`
	LegacyDigestPolicy string `json:"legacy_digest_policy"`
	Expected           struct {
		Action           string `json:"action"`
		ErrorCode        string `json:"error_code"`
		Source           string `json:"authentication_source"`
		VerifiedIdentity bool   `json:"verified_signer_identity"`
	} `json:"expected"`
}

// bodyIntegrityKnownGaps names the matrix rows Middleware does not satisfy.
// A listed row is asserted to still diverge.
var bodyIntegrityKnownGaps = map[string]string{
	"signature-stripped-with-valid-bearer-fallback": "Middleware has no fallback-credential input; an unsigned required request is always refused",
}

// TestBodyIntegrityPolicyVectors realizes each row as a signed (and where
// called for, tampered) request and sends it through Middleware. The SDK has
// no post-parse policy evaluator, and fallback_auth_valid is not an input to
// it: for accept_with_warning, reject_unauthenticated and a fallback accept,
// the test checks only that the request reaches the handler with no verified
// signer, leaving the fallback decision to the handler's own authentication.
func TestBodyIntegrityPolicyVectors(t *testing.T) {
	data, err := os.ReadFile("testdata/request-signing/body-integrity-policy.json")
	require.NoError(t, err)
	var file struct {
		Cases []bodyIntegrityCase `json:"cases"`
	}
	require.NoError(t, json.Unmarshal(data, &file))
	require.Len(t, file.Cases, 17, "vector count changed; review the new cases and the known-gap list")

	seen := make(map[string]bool)
	for _, tc := range file.Cases {
		t.Run(tc.ID, func(t *testing.T) {
			reached, signer, code := runBodyIntegrityCase(t, tc)

			var ok bool
			want := tc.Expected
			switch want.Action {
			case "reject":
				ok = !reached && string(code) == want.ErrorCode
			case "accept", "accept_with_warning", "reject_unauthenticated":
				ok = reached && (signer != nil) == want.VerifiedIdentity
			default:
				t.Fatalf("unknown action %q", want.Action)
			}
			if reason, isGap := bodyIntegrityKnownGaps[tc.ID]; isGap {
				seen[tc.ID] = true
				assert.False(t, ok, "gap %q (%s) appears fixed; remove it from bodyIntegrityKnownGaps", tc.ID, reason)
				return
			}
			assert.True(t, ok, "want %+v; got reached=%t verified=%t code=%q", want, reached, signer != nil, code)
		})
	}
	for id := range bodyIntegrityKnownGaps {
		assert.True(t, seen[id], "known-gap entry %q no longer names a vector case; remove it", id)
	}
}

func runBodyIntegrityCase(t *testing.T, tc bodyIntegrityCase) (reached bool, signer *VerifiedSigner, code ErrorCode) {
	t.Helper()
	const op, method = "update_media_buy", "tasks/cancel"

	profile, policy := ProfileRequestSigningRC, DigestRequired
	if tc.EndpointProfile == "3.1" {
		profile, policy = ProfileRequestSigningLegacy, DigestPolicy(tc.LegacyDigestPolicy)
	}

	pub, priv, err := ed25519.GenerateKey(nil)
	require.NoError(t, err)
	resolver := NewStaticJWKSResolver()
	resolver.Put("kid", &JWK{
		Kid: "kid", Kty: "OKP", Crv: "Ed25519", Alg: "EdDSA", Use: "sig",
		KeyOps: []string{"verify"}, AdcpUse: "request-signing", X: b64UrlEncodeRaw(pub),
	}, "https://agent.example.com")

	body := func(amount int) []byte {
		b, err := json.Marshal(map[string]any{
			"jsonrpc": "2.0", "id": 1, "method": method,
			"params": map[string]any{"amount": amount, "adcp_version": tc.BodyADCPVersion},
		})
		require.NoError(t, err)
		return b
	}
	httpMethod, reader := http.MethodGet, io.Reader(nil)
	if tc.HasBody {
		httpMethod, reader = http.MethodPost, bytes.NewReader(body(1))
	}
	req, err := http.NewRequest(httpMethod, "https://seller.example.com/adcp/"+op, reader)
	require.NoError(t, err)
	if tc.HasBody {
		req.Header.Set("Content-Type", "application/json")
	}

	if tc.SignaturePresent {
		s, err := NewSigner(SignerOptions{KeyID: "kid", PrivateKey: priv, Profile: profile})
		require.NoError(t, err)
		covers := tc.CoversDigest == nil || *tc.CoversDigest
		require.NoError(t, s.SignRequest(req, SignOptions{CoverContentDigest: covers}))
	}
	if tc.HeaderState == "malformed_pair" {
		req.Header.Del(signatureInputHeader)
	}

	// A digest mismatch swaps the body after signing. An invalid signature
	// rewrites the covered Content-Digest, to match the new body or not.
	mismatch := tc.DigestMatches != nil && !*tc.DigestMatches
	forged := tc.SignatureValid != nil && !*tc.SignatureValid
	if mismatch || forged {
		tampered := body(2)
		req.Body = io.NopCloser(bytes.NewReader(tampered))
		req.ContentLength = int64(len(tampered))
		if forged {
			digestOf := tampered
			if mismatch {
				digestOf = body(3)
			}
			req.Header.Set(contentDigestHeader, computeSHA256DigestHeaderForEncoding(digestOf, profile.contentDigestEncoding()))
		}
	}

	opts := MiddlewareOptions{
		Profile:             profile,
		ContentDigestPolicy: policy,
		Resolver:            resolver,
		Revocation:          NewStaticRevocationList(nil),
		OperationResolver:   func(*http.Request) string { return op },
		SchemeOverride:      "https",
		OnReject: func(w http.ResponseWriter, _ *http.Request, e *Error) {
			code = e.Code
			w.WriteHeader(http.StatusUnauthorized)
		},
	}
	switch {
	case slices.Contains([]string{"warn_for", "protocol_methods_warn_for"}, tc.Mode):
		opts.ObserveOnly = true
	case tc.Mode == "required_for":
		opts.RequiredFor = []string{op}
	case tc.Mode == "protocol_methods_required_for":
		opts.ProtocolMethodsRequiredFor = []string{method}
	case tc.Mode != "supported_for" && tc.Mode != "protocol_methods_supported_for":
		t.Fatalf("unknown mode %q", tc.Mode)
	}

	Middleware(opts)(http.HandlerFunc(func(_ http.ResponseWriter, r *http.Request) {
		reached = true
		signer = VerifiedSignerFromContext(r.Context())
	})).ServeHTTP(httptest.NewRecorder(), req)
	return reached, signer, code
}
