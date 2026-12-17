# AdCP 3.x Version Compatibility

The Go SDK is generated from the latest supported AdCP 3.x schema bundle, but
the wire contract is not "latest only." It supports older 3.x clients and
servers, and the frozen v2 module `adcp/` and `adcp/v3` negotiate differently.

## Contract (`adcp/v3`)

`adcp/v3` is generated from the AdCP 3.3.7 bundle, so it has the 3.3 types and
fields, but it still negotiates 3.2: it serves 3.2 by default and does not
advertise 3.3. `SupportedADCPVersions()` and `DefaultADCPVersion()` stop at
`3.2` until the negotiation work for 3.3 lands. A caller can set a 3.3 field on
a request. The SDK does not check it against the version the peer speaks: a
buyer's request carries the field, and a seller built on `Register` decodes it
and hands it to its handler, whatever release the request negotiated. A 3.2
peer that does not know the field ignores it, which is wrong for a field that
narrows targeting, sets a constraint or names an identity (AdCP
`docs/reference/versioning.mdx`, "What can change in a release", rule 4). Two
opt-in guards cover that, and neither changes anything unless used:

- `CheckRequestForVersion(req, "3.2")` returns an error that wraps
  `ErrFieldNotInVersion` and lists, by JSON path, every set field of class
  `FieldRefused` that the release does not define.
  `DroppedFieldsForVersion(req, "3.2")` lists the set fields of class
  `FieldDroppable`, which a 3.2 peer can ignore without changing the result,
  so a caller that translates for an older peer can report what it leaves out.
  For 3.3 and later both return nil.
- `Config.RefuseNewerFields` makes `Register` answer a tool call with
  `UNSUPPORTED_FEATURE` (recovery `correctable`, `error.field` the first path)
  when the release the request negotiates is below 3.3 and it carries a refused
  field. A pin of `3.3` against an agent that lists nothing above `3.2` is
  served as `3.2` and is refused; an agent that lists `3.3` is not affected.

The table covers the properties AdCP 3.3 adds to the tool request schemas of
AdCP 3.2.2 (`schemas/request_guard.py` classes each one and gives the reason).
It does not cover enum values or union arms that 3.3 adds, and it does not list
what releases before 3.2 lack.

- `SupportedADCPVersions()` advertises
  `["3.0", "3.1", "3.2-rc.1", "3.2-rc.3", "3.2"]`.
- Requests without a version pin, or pinned only to major `3`, are served as
  the highest supported stable release (`3.2`).
- A stable pin with an exact match is served as pinned; `3.2.2` normalizes to
  `3.2`. A stable pin with no exact match downshifts to the highest supported
  stable release at or below it, and never resolves onto a prerelease.
- A prerelease pin is served only on an exact match. `3.2-rc.3` is served as
  `3.2-rc.3`; `3.2-rc.2` against the default list returns
  `VERSION_UNSUPPORTED` rather than being served as `3.2`.
- Requests pinned to an unsupported major return `VERSION_UNSUPPORTED`.

## Contract (frozen v2 module `adcp/`)

- `adcp_version` is the buyer's release-precision version pin.
- `adcp_major_version` remains accepted and emitted through 3.x for backward
  compatibility.
- `adcp.ADCPVersion.supported_versions` advertises the release-precision
  versions a seller speaks. By default the SDK advertises `["3.0", "3.1"]`.
- Requests without a version pin are served as the highest supported 3.x
  release.
- Requests pinned to `3.0` are served as `3.0` even when the seller also
  supports `3.1`.
- Requests pinned to a newer supported-minor prerelease can be served by the
  matching stable release. For example, a `3.1-rc.4` request against a seller
  that supports `["3.0", "3.1"]` is served as `3.1`.
- Requests pinned above the seller's support downshift to the highest supported
  release in the same major. For example, a `3.1` request against a `["3.0"]`
  seller is served as `3.0`.
- Requests pinned to an unsupported major return `VERSION_UNSUPPORTED`.
- Full semver build identifiers are normalized before use on the wire: for
  example, `3.1.0-rc.4` becomes `3.1-rc.4`.

## Go Usage

| Helper | Use |
| --- | --- |
| `SupportedADCPVersions()` | Default seller `ADCPVersion.SupportedVersions` value. |
| `DefaultADCPVersion()` | Highest SDK-supported 3.x release for unpinned responses. |
| `VersionEnvelopeFor(version)` | Buyer-side helper for filling `AdcpVersion` and `AdcpMajorVersion` together. |
| `NormalizeADCPVersion(version)` | Convert bundle/build versions such as `3.1.0-rc.4` to wire versions. |
| `NegotiateADCPVersion(requestedVersion, requestedMajor, supported)` | Seller-side compatibility resolution. |

Buyer requests should set both fields through 3.x:

```go
env, ok := adcp.VersionEnvelopeFor("3.2")
if !ok {
    return fmt.Errorf("invalid AdCP version")
}
req := adcp.GetProductsRequest{
    AdcpVersion:      env.AdcpVersion,
    AdcpMajorVersion: env.AdcpMajorVersion,
    BuyingMode:       "brief",
    Brief:            "Launch a test campaign.",
}
```

Sellers using `adcp.Register` get automatic version negotiation for
`get_adcp_capabilities`, including the `protocols` filter on the generated
`GetAdcpCapabilitiesRequest`. Other tool handlers receive the decoded request
type and can call `NegotiateADCPVersion` when they need to choose a
version-specific response shape:

```go
served, ok := adcp.NegotiateADCPVersion(
    req.AdcpVersion,
    req.AdcpMajorVersion,
    adcp.SupportedADCPVersions(),
)
if !ok {
    return nil, adcp.NewError("VERSION_UNSUPPORTED", adcp.ErrorOptions{
        Message: "unsupported AdCP version",
    })
}
```

The convenience response builders keep the existing payload-oriented SDK
surface. If a seller needs to force a full generated response envelope for a
specific tool before the SDK exposes a dedicated builder, it should construct
the generated response type directly and return it in MCP structured content
from a custom handler.

## Type Policy

Go structs are additive across AdCP 3.x minor releases. Fields introduced in
3.1 stay optional unless the schema says otherwise, and deprecated 3.0 fields
remain present while the 3.x protocol requires them for compatibility.

Generated enum aliases preserve unknown string values on JSON decode. Handler
code that needs strict validation should use the generated `Known*Values`,
`IsKnown*`, or `Parse*` helpers.

Strict validators must validate responses against the served `adcp_version`,
not the client pin or the SDK's generated bundle version. This matters for 3.1
tightenings such as required wholesale cache-scope fields: a response served as
`3.0` remains valid even when the latest 3.1 schema has stricter constraints.
