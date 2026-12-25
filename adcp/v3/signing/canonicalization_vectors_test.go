package signing

import (
	"encoding/json"
	"net/url"
	"os"
	"strings"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

// canonicalizationVector is one case of the AdCP canonicalization
// conformance vectors synced from the AdCP bundle in #637
// (testdata/request-signing/canonicalization.json, vectors version 3.2).
type canonicalizationVector struct {
	Name              string `json:"name"`
	InputURL          string `json:"input_url"`
	ExpectedTargetURI string `json:"expected_target_uri"`
	ExpectedAuthority string `json:"expected_authority"`
	Reject            bool   `json:"reject"`
}

// canonicalizationKnownGaps names the vector cases canonicalTargetURI does
// not satisfy yet, with the change that unblocks each. A case listed here is
// asserted to still diverge, so fixing the underlying cause fails this test
// until the entry is removed — the list can only shrink.
//
//   - The three IDN cases need UTS-46 ToASCII inside urlcanon, which means
//     adding golang.org/x/net/idna as urlcanon's first non-test dependency.
//     #639 leaves that dependency decision to the maintainers.
//   - The empty-query and IPv6-zone cases are fixed in urlcanon at main
//     (#641), but this module still pins urlcanon v0.1.0; they pass once
//     the urlcanon 0.1.1 release (#645) lands and the pin moves.
var canonicalizationKnownGaps = map[string]string{
	"idn-to-punycode":                      "idna dependency decision pending (#639)",
	"idn-mixed-case-to-punycode":           "idna dependency decision pending (#639)",
	"idn-u-label-root-dot-stripped":        "idna dependency decision pending (#639)",
	"empty-path-empty-query-becomes-slash": "fixed in urlcanon at main (#641); awaiting the 0.1.1 pin bump (#645)",
	"trailing-empty-query-preserved":       "fixed in urlcanon at main (#641); awaiting the 0.1.1 pin bump (#645)",
	"malformed-ipv6-zone-identifier":       "fixed in urlcanon at main (#641); awaiting the 0.1.1 pin bump (#645)",
}

// TestCanonicalizationVectors runs every case of the synced AdCP
// canonicalization vectors against canonicalTargetURI and
// canonicalAuthority. Before this test the file shipped unread (#639):
// nothing caught the six divergences #639 and #641 describe.
func TestCanonicalizationVectors(t *testing.T) {
	data, err := os.ReadFile("testdata/request-signing/canonicalization.json")
	require.NoError(t, err)
	var file struct {
		Cases []canonicalizationVector `json:"cases"`
	}
	require.NoError(t, json.Unmarshal(data, &file))
	require.Len(t, file.Cases, 41, "vector count changed; review the new cases and the known-gap list")

	seenGaps := make(map[string]bool)
	for _, tc := range file.Cases {
		t.Run(tc.Name, func(t *testing.T) {
			got, err := canonicalTargetURI(tc.InputURL)
			if reason, isGap := canonicalizationKnownGaps[tc.Name]; isGap {
				seenGaps[tc.Name] = true
				// Pin the divergence: the case must NOT yet behave as the
				// vector requires. When it starts to, this fails and the
				// gap entry comes out.
				if tc.Reject {
					assert.NoError(t, err, "gap %q (%s) appears fixed; remove it from canonicalizationKnownGaps", tc.Name, reason)
				} else if err == nil {
					assert.NotEqual(t, tc.ExpectedTargetURI, got, "gap %q (%s) appears fixed; remove it from canonicalizationKnownGaps", tc.Name, reason)
				}
				return
			}
			if tc.Reject {
				require.Error(t, err, "vector %q must be rejected", tc.Name)
				return
			}
			require.NoError(t, err)
			assert.Equal(t, tc.ExpectedTargetURI, got)

			u, perr := url.Parse(tc.InputURL)
			require.NoError(t, perr)
			scheme := strings.ToLower(u.Scheme)
			assert.Equal(t, tc.ExpectedAuthority, canonicalAuthority(u.Host, scheme))
		})
	}
	for name := range canonicalizationKnownGaps {
		assert.True(t, seenGaps[name], "known-gap entry %q no longer names a vector case; remove it", name)
	}
}
