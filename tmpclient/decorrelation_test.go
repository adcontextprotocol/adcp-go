package tmpclient

import (
	"context"
	"io"
	"net/http"
	"strings"
	"sync"
	"testing"
	"testing/synctest"
	"time"

	"github.com/adcontextprotocol/adcp-go/tmproto"
	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

// arrivals is a RoundTripper that records how long after start each path was
// requested. It does no I/O, so it runs on synctest's fake clock.
type arrivals struct {
	mu    sync.Mutex
	start time.Time
	at    map[string]time.Duration
}

func (a *arrivals) RoundTrip(r *http.Request) (*http.Response, error) {
	a.mu.Lock()
	defer a.mu.Unlock()
	a.at[r.URL.Path] = time.Since(a.start)
	return &http.Response{
		StatusCode: http.StatusOK,
		Header:     http.Header{},
		Body:       io.NopCloser(strings.NewReader(`{}`)),
		Request:    r,
	}, nil
}

func activateArrivals(t *testing.T, opts ...Option) map[string]time.Duration {
	t.Helper()
	a := &arrivals{start: time.Now(), at: map[string]time.Duration{}}
	c := NewClient("http://router.test", append(opts, WithHTTPClient(&http.Client{Transport: a}))...)
	_, err := c.Activate(context.Background(), &ActivateParams{
		PropertyRID:    "0192f6e0-1234-7890-abcd-0123456789ab",
		PropertyID:     "prop-1",
		PropertyType:   tmproto.PropertyTypeWebsite,
		PlacementID:    "top-banner",
		SellerAgentURL: "https://seller.example.com/agent",
		UserToken:      "tok-abc",
		UIDType:        tmproto.UIDTypeUID2,
		PackageIDs:     []string{"pkg-1"},
	})
	require.NoError(t, err)
	require.Len(t, a.at, 2)
	return a.at
}

func TestDecorrelation_OffByDefault(t *testing.T) {
	for name, opts := range map[string][]Option{
		"no option": nil,
		"zero":      {WithDecorrelationMax(0)},
		"negative":  {WithDecorrelationMax(-time.Second)},
	} {
		t.Run(name, func(t *testing.T) {
			synctest.Test(t, func(t *testing.T) {
				at := activateArrivals(t, opts...)
				assert.Zero(t, at["/tmp/context"])
				assert.Zero(t, at["/tmp/identity"])
			})
		})
	}
}

func TestDecorrelation_DelaysOnlyIdentity(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		const max = time.Hour
		seen := map[time.Duration]bool{}
		for range 50 {
			at := activateArrivals(t, WithDecorrelationMax(max))
			assert.Zero(t, at["/tmp/context"], "context request must not wait")
			assert.GreaterOrEqual(t, at["/tmp/identity"], time.Duration(0))
			assert.Less(t, at["/tmp/identity"], max)
			seen[at["/tmp/identity"]] = true
		}
		assert.Greater(t, len(seen), 1, "the delay must vary between requests")
	})
}

func TestDecorrelation_StopsWhenContextIsDone(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		a := &arrivals{start: time.Now(), at: map[string]time.Duration{}}
		// Over a window this large, a draw below the 1ns deadline does not happen.
		c := NewClient("http://router.test",
			WithHTTPClient(&http.Client{Transport: a}), WithDecorrelationMax(1<<62))
		ctx, cancel := context.WithTimeout(context.Background(), time.Nanosecond)
		defer cancel()

		_, err := c.IdentityMatch(ctx, &tmproto.IdentityMatchRequest{
			SellerAgentURL: "https://seller.example.com/agent",
			Identities:     []tmproto.IdentityToken{{UserToken: "tok-abc", UIDType: tmproto.UIDTypeUID2}},
			PackageIDs:     []string{"pkg-1"},
		})
		require.ErrorIs(t, err, context.DeadlineExceeded)
		assert.Equal(t, time.Nanosecond, time.Since(a.start), "must return at the deadline")
		assert.Empty(t, a.at, "no request may be sent")
	})
}
