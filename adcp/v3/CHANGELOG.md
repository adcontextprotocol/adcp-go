# Changelog

## [3.3.0-beta.2](https://github.com/adcontextprotocol/adcp-go/compare/adcp/v3.3.0-beta.1...adcp/v3.3.0-beta.2) (2027-01-02)


### Bug Fixes

* **adcp/v3/signing:** accept a bodyless request without content-digest under DigestRequired ([#647](https://github.com/adcontextprotocol/adcp-go/issues/647)) ([26409a9](https://github.com/adcontextprotocol/adcp-go/commit/26409a970e05f2ed97f358920d23b1bc2bef4990))

## [3.3.0-beta.1](https://github.com/adcontextprotocol/adcp-go/compare/adcp/v3.3.0-beta.0...adcp/v3.3.0-beta.1) (2026-12-25)


### Features

* **adcp/v3:** add revision_id and localization to CreativeInput ([#581](https://github.com/adcontextprotocol/adcp-go/issues/581)) ([e4e388f](https://github.com/adcontextprotocol/adcp-go/commit/e4e388f30db8729cf897e25f3b6dce419207cc28))
* **adcp/v3:** add three schema fields missing from hand-written types ([#620](https://github.com/adcontextprotocol/adcp-go/issues/620)) ([0ebfadb](https://github.com/adcontextprotocol/adcp-go/commit/0ebfadb537603b3a7eee4f4ac0e1214774c5eff4))
* **adcp/v3:** adopt the AdCP 3.3.7 bundle ([#637](https://github.com/adcontextprotocol/adcp-go/issues/637)) ([bbd6192](https://github.com/adcontextprotocol/adcp-go/commit/bbd619200318fe562224a85f6cb32e2fd3b16d3c))
* **adcp/v3:** generate list_products request and response types ([#616](https://github.com/adcontextprotocol/adcp-go/issues/616)) ([a9754a5](https://github.com/adcontextprotocol/adcp-go/commit/a9754a549a81bf54d43a308f1c5a85eab0cca04c))
* **adcp/v3:** generate report_usage request and response types ([#626](https://github.com/adcontextprotocol/adcp-go/issues/626)) ([3433072](https://github.com/adcontextprotocol/adcp-go/commit/3433072b7bf00bca37967dcb7c52241e12692c35))
* **adcp/v3:** generate typed ProductOfferFilters for criteria.offer_filters ([#604](https://github.com/adcontextprotocol/adcp-go/issues/604)) ([eebca87](https://github.com/adcontextprotocol/adcp-go/commit/eebca87ce7b7b84717d42f75705d3c4a04f8f38e))
* **adcp/v3:** send explicit null and zero values with NullFields and ForceSendFields ([#636](https://github.com/adcontextprotocol/adcp-go/issues/636)) ([311f526](https://github.com/adcontextprotocol/adcp-go/commit/311f526668d7d7235759a5863528263f8750e4e3))


### Bug Fixes

* **adcp/v3:** add the fields SignalFilters, ResolvedCollection and GovernanceResult drop ([4925871](https://github.com/adcontextprotocol/adcp-go/commit/4925871b31bfd42976d106b552b8b2954297229f))
* **adcp/v3:** add the fields SignalFilters, ResolvedCollection and GovernanceResult drop ([a877983](https://github.com/adcontextprotocol/adcp-go/commit/a87798338cb38a52861007a06ef7394a7c121906)), closes [#613](https://github.com/adcontextprotocol/adcp-go/issues/613)
* **adcp/v3:** add the missing account and brand reference fields ([#627](https://github.com/adcontextprotocol/adcp-go/issues/627)) ([5126bac](https://github.com/adcontextprotocol/adcp-go/commit/5126bac3c74a2a5452f53d81c6c0f86b10873928))
* **adcp/v3:** emit confirmed_at as null on unconfirmed media buys ([#629](https://github.com/adcontextprotocol/adcp-go/issues/629)) ([21e18df](https://github.com/adcontextprotocol/adcp-go/commit/21e18df5dac8447c84da354ae87e0504de7790d1))
* **adcp/v3:** emit protocol-envelope status from every response builder ([#625](https://github.com/adcontextprotocol/adcp-go/issues/625)) ([ab506a8](https://github.com/adcontextprotocol/adcp-go/commit/ab506a80be5d0642f3d80f5d8ac3f4726de389b4))
* **adcp/v3:** encode and decode PreviewRender per its schema ([#628](https://github.com/adcontextprotocol/adcp-go/issues/628)) ([e88b884](https://github.com/adcontextprotocol/adcp-go/commit/e88b88413898b6c8d8853b8c19906d88ec921120))
* **adcp/v3:** encode CancellationFee amount and rate for the fee type that requires them ([#640](https://github.com/adcontextprotocol/adcp-go/issues/640)) ([85e586c](https://github.com/adcontextprotocol/adcp-go/commit/85e586c7d019c301e113c4400f62da4eddba18bf))
* **adcp/v3:** encode governance, collection list and plan types per their schemas ([#633](https://github.com/adcontextprotocol/adcp-go/issues/633)) ([b20bcc2](https://github.com/adcontextprotocol/adcp-go/commit/b20bcc2ce784861f86b8139e7b52464a1c697e6d))
* **adcp/v3:** keep an empty approved_sellers list on the wire ([#594](https://github.com/adcontextprotocol/adcp-go/issues/594)) ([88fcab7](https://github.com/adcontextprotocol/adcp-go/commit/88fcab7228d0db4a6d06347a0b6cdfba2ad56144)), closes [#536](https://github.com/adcontextprotocol/adcp-go/issues/536)
* **adcp/v3:** keep an empty products list on a standard get_products response ([#630](https://github.com/adcontextprotocol/adcp-go/issues/630)) ([23f9cff](https://github.com/adcontextprotocol/adcp-go/commit/23f9cffdd097c7491f21fee7519f0ce88303795e))
* **adcp:** resolve account_id-only refs, reject invalid refs, lookup-only reference resolvers ([#547](https://github.com/adcontextprotocol/adcp-go/issues/547) bugs 1+3) ([#554](https://github.com/adcontextprotocol/adcp-go/issues/554)) ([235caaf](https://github.com/adcontextprotocol/adcp-go/commit/235caafa05cde0a4c8e20f8287f89723afe6cb5b))

## [3.3.0-beta.0](https://github.com/adcontextprotocol/adcp-go/compare/adcp/v3.2.1...adcp/v3.3.0-beta.0) (2026-11-02)


### Features

* **adcp/v3:** add Optional[T] for three-state request fields ([#595](https://github.com/adcontextprotocol/adcp-go/issues/595)) ([bb0fe57](https://github.com/adcontextprotocol/adcp-go/commit/bb0fe57b3dd4390298e62d607cd40698c17302d0)), closes [#536](https://github.com/adcontextprotocol/adcp-go/issues/536)
* **adcp/v3:** generate accept_proposal and buy_products with unions behind allOf/$ref ([#589](https://github.com/adcontextprotocol/adcp-go/issues/589)) ([ccc7a3c](https://github.com/adcontextprotocol/adcp-go/commit/ccc7a3c5ccef1d33b9440c36577fdc4d7f3875e2))
* **adcp/v3:** generate control_media_buy request and response types ([#596](https://github.com/adcontextprotocol/adcp-go/issues/596)) ([511a82b](https://github.com/adcontextprotocol/adcp-go/commit/511a82b6f1b820117cd56afa5014a5ce375ceabc))
* **adcp/v3:** generate request_proposals and decline_proposals types ([#563](https://github.com/adcontextprotocol/adcp-go/issues/563)) ([7de0cbe](https://github.com/adcontextprotocol/adcp-go/commit/7de0cbee4ff877583649d6a6736e404e66c61b85))
* **adcp/v3:** generate validate_input request, response and result types ([#555](https://github.com/adcontextprotocol/adcp-go/issues/555)) ([0e948ac](https://github.com/adcontextprotocol/adcp-go/commit/0e948ac64793e71966a0081fd4cbe123b8f36755))
* **adcp:** adopt the AdCP 3.2.2 schema bundle ([5949251](https://github.com/adcontextprotocol/adcp-go/commit/594925166376e225110b2f5dffb42577bc3327f3))
* **adcp:** bearer auth, principal context, and RequirePrincipal ([0d9f04a](https://github.com/adcontextprotocol/adcp-go/commit/0d9f04aa1099db0e05e2d7f2272ce6ac4ca0720d))
* **adcp:** bearer auth, request principals, and RequirePrincipal ([a726bf2](https://github.com/adcontextprotocol/adcp-go/commit/a726bf2dc5842987f2831a1e08a346f677cd9937))
* **adcp:** keep anonymous_discovery consistent with RequirePrincipal ([d2fb00b](https://github.com/adcontextprotocol/adcp-go/commit/d2fb00b7876a0173a4b102bd2834d9be10f50877))
* **adcp:** serve AdCP 3.2 as the default wire version ([b1fc062](https://github.com/adcontextprotocol/adcp-go/commit/b1fc062a084906061db8b65ce49e312c73ca586e))
* adopt AdCP 3.2.0-rc.3 protocol additions ([f0be265](https://github.com/adcontextprotocol/adcp-go/commit/f0be2658bf58482967297720d717b5ac9cbc6a1b))
* adopt AdCP 3.2.0-rc.3 protocol additions ([#536](https://github.com/adcontextprotocol/adcp-go/issues/536)) ([363701f](https://github.com/adcontextprotocol/adcp-go/commit/363701f032b1765e25626899c232d04dddaffa54))
* **idempotency:** hash-fenced claim replace/release for PgBackend ([b110ba8](https://github.com/adcontextprotocol/adcp-go/commit/b110ba8dc3708d83e1079ff118eabedd4dad4115))
* **identity:** one delegation-chain rule for demand-side grants ([#601](https://github.com/adcontextprotocol/adcp-go/issues/601)) ([1b1eaf2](https://github.com/adcontextprotocol/adcp-go/commit/1b1eaf257629046c84f7870d4ab59c57b7af18de))
* **identity:** re-pin identity schemas and vectors to AdCP 3.3.0-beta.3 ([#603](https://github.com/adcontextprotocol/adcp-go/issues/603)) ([356f2b2](https://github.com/adcontextprotocol/adcp-go/commit/356f2b2631ecf75927eaafebe1cf3e21784a40c6))
* **identity:** verify JWS artifacts on the issuer's Web Bot Auth key directory ([#584](https://github.com/adcontextprotocol/adcp-go/issues/584)) ([3aa1ee7](https://github.com/adcontextprotocol/adcp-go/commit/3aa1ee7e074dad21db09c9a654de8448233a2b2e))
* **signing,identity:** experimental AdCP 3.3 agent identity (Web Bot Auth, trust.json, grants) ([#558](https://github.com/adcontextprotocol/adcp-go/issues/558)) ([55ddbc1](https://github.com/adcontextprotocol/adcp-go/commit/55ddbc1dcc5226fdd75a450d483514a9d8fbe187))
* **signing:** align Web Bot Auth with the final profile (adcp[#7894](https://github.com/adcontextprotocol/adcp-go/issues/7894)) ([#571](https://github.com/adcontextprotocol/adcp-go/issues/571)) ([2586e1c](https://github.com/adcontextprotocol/adcp-go/commit/2586e1c716bb55a626dfdb2658ed9a85e69abff4))
* **signing:** cap agent response size at 4 MiB by default ([#561](https://github.com/adcontextprotocol/adcp-go/issues/561)) ([539631e](https://github.com/adcontextprotocol/adcp-go/commit/539631ed07ed64b4fda225e28fccf6371f5e9e21))


### Bug Fixes

* **adcp/v3:** keep the required field on validate_input warnings, and lint for it ([#565](https://github.com/adcontextprotocol/adcp-go/issues/565)) ([ffb6314](https://github.com/adcontextprotocol/adcp-go/commit/ffb63141e529935fbf099d30368524c48952b6b3))
* **adcp:** adopt protocol 3.2.0-rc.3 bundle ([ebf1a10](https://github.com/adcontextprotocol/adcp-go/commit/ebf1a101c33f47e2d386d3035ebf9e59040ff5a1))
* **adcp:** adopt protocol 3.2.0-rc.3 bundle ([69a0b8f](https://github.com/adcontextprotocol/adcp-go/commit/69a0b8fccc29f568be5e3e4795d8ccbc5fb7fa91))
* **adcp:** bind the tool name into the idempotency request hash ([0b1e7d9](https://github.com/adcontextprotocol/adcp-go/commit/0b1e7d92cf5bc911a301d8ad9d3667cb59b08428))
* **adcp:** deduplicate mutating tools in Register and emit IDEMPOTENCY_IN_FLIGHT ([7324270](https://github.com/adcontextprotocol/adcp-go/commit/732427085e3368f2f6ad0c11496cd4c5eb11ef08))
* **adcp:** deduplicate mutating tools in Register via idempotency store ([a653e15](https://github.com/adcontextprotocol/adcp-go/commit/a653e158e20fcb084eeb4746e9d825bceb8d6e55))
* **adcp:** deduplicate reporting sync tools through the idempotency store ([d799717](https://github.com/adcontextprotocol/adcp-go/commit/d799717d576b6946d27596887d25bec285857a12))
* **adcp:** drop cached context on idempotent replay; document principal scoping ([110b878](https://github.com/adcontextprotocol/adcp-go/commit/110b87878f3e36a254d0b7d0d08fc78479f3cd0d))
* **adcp:** fence legacy "retry" recovery and let schema-transient codes win ([efa3477](https://github.com/adcontextprotocol/adcp-go/commit/efa34776f3ed88174f02fbe46db421ba81f14009))
* **adcp:** keep verifier errors off the wire and clarify principal sources ([76e659d](https://github.com/adcontextprotocol/adcp-go/commit/76e659d3970b8addcf6bf89198694b6bfcd7e17e))
* **adcp:** make Config.Idempotency optional and advertise supported:false without it ([13c6641](https://github.com/adcontextprotocol/adcp-go/commit/13c664165092e01f591b6925e231315e9dc07f27))
* **adcp:** map idempotency store failures to SERVICE_UNAVAILABLE ([9e9f789](https://github.com/adcontextprotocol/adcp-go/commit/9e9f789d3f1fd3f58cde149ab90719cb53af530d))
* **adcp:** reject bearer tokens without a usable principal ([1968048](https://github.com/adcontextprotocol/adcp-go/commit/19680489532dd027cb73edc95a900b55b99334fc))
* **adcp:** scope idempotency keys by MCP session and refuse unscoped calls ([8d2117a](https://github.com/adcontextprotocol/adcp-go/commit/8d2117a247b571b2921b026d7c600b8c5c768c51))
* **adcp:** scope idempotency keys by principal only, never the MCP session ID ([2d94af4](https://github.com/adcontextprotocol/adcp-go/commit/2d94af401180dcf2afdd10d1132b1b10a0fab555))
* **adcp:** set explicit recovery on idempotency errors instead of reworking defaultRecovery ([87c7235](https://github.com/adcontextprotocol/adcp-go/commit/87c723568bcddae60f44aa4d9205a8f13a3d3f6d))
* **adcp:** validate idempotency_key before resolving the principal ([47f0a70](https://github.com/adcontextprotocol/adcp-go/commit/47f0a70ece071bed744fed8b2be68665437ce831))
* **adcp:** validate idempotency_key format even without a store ([a28e7cc](https://github.com/adcontextprotocol/adcp-go/commit/a28e7cc10dde2a0920a190460cf743a1549e63dd))
* add reporting schema fields to SCHEMA_32_RC_ANY_FIELDS ([4305cd6](https://github.com/adcontextprotocol/adcp-go/commit/4305cd68f4f192a1196f67193ecb0f53c819926c))
* **idempotency:** bound claim finalize and release with a timeout ([1d1b893](https://github.com/adcontextprotocol/adcp-go/commit/1d1b8930f613ec07b77bb78677f4f83484b088e8))
* **idempotency:** build ContextIDScope with EncodeScope ([207c453](https://github.com/adcontextprotocol/adcp-go/commit/207c453da9d8dfd4de0fc423d09d1112fd81c6fe))
* **idempotency:** claim keys before executing to emit IDEMPOTENCY_IN_FLIGHT ([a3fab26](https://github.com/adcontextprotocol/adcp-go/commit/a3fab26423e213368937ede4e23a45c9ac726701))
* **idempotency:** fence unknown Register mutation outcomes and log their cause ([2b95de6](https://github.com/adcontextprotocol/adcp-go/commit/2b95de64ce4ee47bb774d8e65aa63e194927ea2f))
* **idempotency:** keep the key fenced when a handler outcome is unknown ([28268f7](https://github.com/adcontextprotocol/adcp-go/commit/28268f7e3de28e2b8e907459f4c9cc2d359321fa))
* **idempotency:** keep the payload binding after a handler failure ([0772d93](https://github.com/adcontextprotocol/adcp-go/commit/0772d93b338d40f244cad2c69399048b37ecadd5))
* **idempotency:** keep unresolved claims fenced instead of expiring them ([41c2d08](https://github.com/adcontextprotocol/adcp-go/commit/41c2d08e17dbd9d42233e9112793ebe9867c294c))
* **idempotency:** length-prefix scope components so scopes cannot collide ([244232f](https://github.com/adcontextprotocol/adcp-go/commit/244232fa6e9c7f79bea5bf2a3562d4dc60b73829))
* **idempotency:** length-prefix scope components so scopes cannot collide ([c28b857](https://github.com/adcontextprotocol/adcp-go/commit/c28b857d79d7d44bb8de9652c3a1a5b92adbb1ad))
* **idempotency:** report lost claims and sweep only past the clock-skew window ([c430f06](https://github.com/adcontextprotocol/adcp-go/commit/c430f06a6c8d46a47db5cea9719962603b46c40d))
* **idempotency:** store empty response instead of NULL in PgBackend ([367b058](https://github.com/adcontextprotocol/adcp-go/commit/367b05855266ed5ce490ddfdd192c090bbf6176a))
* **identity:** grantee must be a registrable domain ([#583](https://github.com/adcontextprotocol/adcp-go/issues/583)) ([fa9d489](https://github.com/adcontextprotocol/adcp-go/commit/fa9d4893e8c2d4777e4f469edc2775a8c6251902))
* **identity:** implicit grant authority extends to the brand's house ([#592](https://github.com/adcontextprotocol/adcp-go/issues/592)) ([235d1d7](https://github.com/adcontextprotocol/adcp-go/commit/235d1d75d11285b5162bb518c12389c202fc0b23))
* keep v2 README and skill examples unchanged; annotate schema read for gosec ([bc9077d](https://github.com/adcontextprotocol/adcp-go/commit/bc9077dd495f5fbd0b6c7b50b8a7b8cd21a8dab7))
* regenerate types_gen.go after KNOWN_TYPES update ([ec588cb](https://github.com/adcontextprotocol/adcp-go/commit/ec588cb386b9cfafad26ac54fdf9ac3d63b6b20d))
* **server:** include required status in the catalog response envelope ([400237b](https://github.com/adcontextprotocol/adcp-go/commit/400237b05dbe4e046c5ea4fe9a1422a4059d9ad1))
* **server:** include required status in the catalog response envelope ([36ffe0d](https://github.com/adcontextprotocol/adcp-go/commit/36ffe0d4a88b0a2571aa97d754945951284b689e)), closes [#533](https://github.com/adcontextprotocol/adcp-go/issues/533)
* **signing:** accept additional covered components under the RFC 9421 profile ([#557](https://github.com/adcontextprotocol/adcp-go/issues/557)) ([ad0c47f](https://github.com/adcontextprotocol/adcp-go/commit/ad0c47fd4a4188661ac9124f537038ea769b6a7b))
* **signing:** match standard Web Bot Auth, graded by Cloudflare's web-bot-auth ([#580](https://github.com/adcontextprotocol/adcp-go/issues/580)) ([15505d5](https://github.com/adcontextprotocol/adcp-go/commit/15505d59caa8d27a306610efce9b76a4c461b15f))
* **signing:** use go-jose for JWS, JWK decoding and RFC 7638 thumbprints ([#568](https://github.com/adcontextprotocol/adcp-go/issues/568)) ([a1e0484](https://github.com/adcontextprotocol/adcp-go/commit/a1e0484e7335b107d49e50258150421d644e00c3))
* **signing:** use only validly signed directory keys, as adcp[#7894](https://github.com/adcontextprotocol/adcp-go/issues/7894) now requires ([#585](https://github.com/adcontextprotocol/adcp-go/issues/585)) ([84b287f](https://github.com/adcontextprotocol/adcp-go/commit/84b287f76b220b95fb55bab94ffcec9d9651daa0))
* **version:** honor exact prerelease pins in 3.x negotiation ([50d659e](https://github.com/adcontextprotocol/adcp-go/commit/50d659ea708907b944dfc3e9227c66f82124dd5f))
* **version:** honor exact prerelease pins in 3.x negotiation ([8a1f40a](https://github.com/adcontextprotocol/adcp-go/commit/8a1f40a7ac400b49695e02c8f0673a6fdf163556)), closes [#527](https://github.com/adcontextprotocol/adcp-go/issues/527)
* **webhook:** bound the publisher's response drain ([3e27922](https://github.com/adcontextprotocol/adcp-go/commit/3e2792233b65ca07219ea0623a7c60367a84d02e)), closes [#562](https://github.com/adcontextprotocol/adcp-go/issues/562)
* **webhook:** return 503 with Retry-After for in-flight duplicate deliveries ([52a36b2](https://github.com/adcontextprotocol/adcp-go/commit/52a36b29c819490a426add3570b2312e325396a7))

## [3.2.1](https://github.com/adcontextprotocol/adcp-go/compare/adcp/v3.2.0...adcp/v3.2.1) (2026-09-05)


### Bug Fixes

* **adcp:** adopt protocol 3.2.0-rc.1 ([#493](https://github.com/adcontextprotocol/adcp-go/issues/493)) ([e9543ab](https://github.com/adcontextprotocol/adcp-go/commit/e9543abf0d75c671874cda0f5e0d8fe4081b7639))

## [3.2.0](https://github.com/adcontextprotocol/adcp-go/compare/adcp/v3.1.0...adcp/v3.2.0) (2026-09-04)


### Features

* **signing:** ship signing/signingtest subpackage + ObserveOnly mode ([5a7f90d](https://github.com/adcontextprotocol/adcp-go/commit/5a7f90d037eed3a0ecea439e7cf7fbad2d46947c))

## [3.1.0](https://github.com/adcontextprotocol/adcp-go/compare/adcp/v3.0.0...adcp/v3.1.0) (2026-08-30)


### Features

* **negotiation:** add AdCP 3.2 proposal APIs ([#467](https://github.com/adcontextprotocol/adcp-go/issues/467)) ([a2fcf7d](https://github.com/adcontextprotocol/adcp-go/commit/a2fcf7d552dd5cda0d9d0f4b5e8b7cfc7a85c477))

## [2.1.0](https://github.com/adcontextprotocol/adcp-go/compare/adcp-v2.0.1...adcp-v2.1.0) (2026-06-18)


### Features

* **adcp:** pin schemas to AdCP 3.1.0 ([#388](https://github.com/adcontextprotocol/adcp-go/issues/388)) ([b799400](https://github.com/adcontextprotocol/adcp-go/commit/b7994000296aba7f329c3fe802492e14abbdfeb4))
* **context-agent:** registry-fed property bitmap + context-signal targeting ([0d8d1fe](https://github.com/adcontextprotocol/adcp-go/commit/0d8d1fe43f991fea995a37cacaa87de450378f4f))
* **targeting:** canonicalize seller_agent_url via shared urlcanon ([c722633](https://github.com/adcontextprotocol/adcp-go/commit/c722633e8fcac0d8d631d63ac37c11884a4c588b))
* **targeting:** canonicalize seller_agent_url via shared urlcanon ([2416ac1](https://github.com/adcontextprotocol/adcp-go/commit/2416ac18602af50c057033e4b418b909d2c5819b))


### Bug Fixes

* harden AddTool permissive schema traversal ([3cba266](https://github.com/adcontextprotocol/adcp-go/commit/3cba2663d11a1f944d56542868d14424d2ba32ed))
* **schemas:** reconcile rc.11 hand-written type drift + optional-numeric pointers ([d367d9b](https://github.com/adcontextprotocol/adcp-go/commit/d367d9be715091aa6c957ccef6b0a4918d22b6e1))
* **schemas:** type structured build_creative fields; allowlist genuinely-open ones ([6f9f0c1](https://github.com/adcontextprotocol/adcp-go/commit/6f9f0c16aeb1713445574ecf7d3f1bf3fff4d106))

## [2.0.1](https://github.com/adcontextprotocol/adcp-go/compare/adcp-v2.0.0...adcp-v2.0.1) (2026-05-31)


### Bug Fixes

* **reference-seller:** pass 8.1 storyboard gate ([82c9187](https://github.com/adcontextprotocol/adcp-go/commit/82c918704452049b1223563bc2fa76b58757798e))

## [2.0.0](https://github.com/adcontextprotocol/adcp-go/compare/adcp-v1.0.0...adcp-v2.0.0) (2026-05-30)


### ⚠ BREAKING CHANGES

* **adcp:** enforce optional scalar pointer policy
* **adcp:** 3.1.0-rc.4 removes MediaBuyActionModeRequiresProposal, changes GetSignalsResponse.Signals from []SignalListing to []GetSignalsResponseSignal, and removes SignalDataSubjectRights.GpcHonored. Callers should migrate requires_proposal handling to requires_approval plus ProposalStatus, use the typed GetSignalsResponseSignal row shape for get_signals responses, and read GPC posture from the remaining consent/rights fields where applicable.
* **adcp:** type get products refinement items
* **adcp:** generate typed response union interfaces
* **adcp:** type forced test controller directives
* **adcp:** type report plan outcome seller response
* **adcp:** type preview creative request items
* **adcp:** type sync governance account results
* **tmproto:** sync 3.1.0-rc.3 schemas
* **adcp:** GetPlanAuditLogsResponse.Plans now uses []PlanAuditLog instead of []any.
* **adcp:** CheckGovernanceResponse.Conditions now uses []CheckGovernanceCondition instead of []any.
* **adcp:** CheckGovernanceResponse.Findings and ReportPlanOutcomeResponse.Findings now use typed finding structs instead of []any.
* **adcp:** SyncPlansResponse.Plans now uses []SyncPlansPlan instead of []any.
* **adcp:** GetProductsResponse.Incomplete now uses []GetProductsIncompleteItem instead of []any.
* **adcp:** PolicyEntry.Exemplars now uses *PolicyExemplars instead of any.
* **adcp:** ReportPlanOutcomeResponse.PlanSummary now uses *ReportPlanOutcomePlanSummary instead of any.
* **adcp:** ReportPlanOutcomeRequest.Error now uses *ReportPlanOutcomeError instead of any.
* **adcp:** ReportPlanOutcomeRequest.Delivery now uses *ReportPlanOutcomeDelivery instead of any.
* **adcp:** CheckGovernanceRequest.DeliveryMetrics now uses *GovernanceDeliveryMetrics instead of any.
* **adcp:** Targeting.GeoProximity now uses []GeoProximityTarget instead of []any.
* **adcp:** GetProductsRequest.Filters now uses *ProductFilters instead of any.
* **adcp:** CreativeFormat.SupportedMacros is now []string and UserMatch.UIDs is now []UserMatchUID instead of []any.
* **adcp:** CreativeBrief.Compliance, EventCustomData.Contents, and PolicyCategoryDefinition.RegulatoryFrameworks now use schema-backed generated types instead of any.
* **adcp:** AccountSetup.Message now always marshals when AccountSetup is present to match the schema-required message field.
* **adcp:** CreativeBriefMessaging.Cta is now CreativeBriefMessaging.CTA. This is a Go source-only rename; wire JSON remains cta.
* **adcp:** Account.Setup is now *AccountSetup and CreativeBrief.Messaging is now *CreativeBriefMessaging.
* **adcp:** PerformanceFeedback.MeasurementPeriod is now DatetimeRange and PlannedDelivery.Geo is now *PlannedDeliveryGeo.
* **adcp:** ListCreativesRequest.Sort is now *ListCreativesSort and ArtifactWebhookPayload.Pagination is now *ArtifactWebhookPagination.
* **adcp:** optional package numeric request fields now use *float64 so explicit zero values survive omitempty. Use adcp.Float64 or adcp.Ptr for PackageInput.BidPrice, PackageInput.Impressions, PackageUpdate.Budget, PackageUpdate.BidPrice, PackageUpdate.Impressions, and KeywordTargetUpdate.BidPrice.
* **adcp:** preserve optional numeric zero values ([#223](https://github.com/adcontextprotocol/adcp-go/issues/223))
* **adcp:** OptimizationGoal.Target now uses adcp.OptimizationGoalTarget instead of any.
* **adcp:** Package.OptimizationGoals, PackageInput.OptimizationGoals, and PackageUpdate.OptimizationGoals now use []adcp.OptimizationGoal instead of []any.
* **adcp:** type media buy status filter unions ([#179](https://github.com/adcontextprotocol/adcp-go/issues/179))
* **adcp:** type delivery reporting request refs
* **adcp:** type media buy acceptance webhooks
* **adcp:** type proposal and installment refs
* **adcp:** type card and provenance refs ([#171](https://github.com/adcontextprotocol/adcp-go/issues/171))
* **adcp:** type delivery and product inline refs ([#170](https://github.com/adcontextprotocol/adcp-go/issues/170))
* **adcp:** type more closed inline refs ([#169](https://github.com/adcontextprotocol/adcp-go/issues/169))
* **adcp:** type closed generated inline refs ([#168](https://github.com/adcontextprotocol/adcp-go/issues/168))
* **adcp:** generate flattened core oneof refs ([#161](https://github.com/adcontextprotocol/adcp-go/issues/161))
* **adcp:** type generated forecast and creative refs ([#160](https://github.com/adcontextprotocol/adcp-go/issues/160))
* **adcp:** several Product and Package fields are typed instead of any.
* **adcp:** GetAdcpCapabilitiesResponse capability blocks are typed instead of any.
* **adcp:** several generated SDK fields that were any are now schema-backed typed structs or typed slices.
* **adcp:** generate media-buy schema helpers
* **adcp:** type media-buy seller follow-ups

### Features

* **adcp:** add typed validation helpers ([#227](https://github.com/adcontextprotocol/adcp-go/issues/227)) ([5a90e03](https://github.com/adcontextprotocol/adcp-go/commit/5a90e03bbedfd389e867c6a370e3ad6ac9271430))
* **adcp:** add union helper constructors ([#184](https://github.com/adcontextprotocol/adcp-go/issues/184)) ([f189179](https://github.com/adcontextprotocol/adcp-go/commit/f18917950a4e98cf714a15d754469fc554648ccd))
* **adcp:** alias create media buy result to response union ([67619ba](https://github.com/adcontextprotocol/adcp-go/commit/67619ba7889b43cb765f3f53c508abd2ff04aca1)), closes [#334](https://github.com/adcontextprotocol/adcp-go/issues/334)
* **adcp:** detect hand-written inline schema divergence ([2cb0289](https://github.com/adcontextprotocol/adcp-go/commit/2cb0289863461ded2d9aecceaa68fb360932cb6d)), closes [#272](https://github.com/adcontextprotocol/adcp-go/issues/272)
* **adcp:** enforce optional scalar pointer policy ([b75fe86](https://github.com/adcontextprotocol/adcp-go/commit/b75fe86755c84f0ba63ea4734cea7c824281f7c5))
* **adcp:** generate enum validation helpers ([#193](https://github.com/adcontextprotocol/adcp-go/issues/193)) ([7bbf595](https://github.com/adcontextprotocol/adcp-go/commit/7bbf595346061f8ff671ea10dfec6eeefea902dc))
* **adcp:** generate flattened core oneof refs ([#161](https://github.com/adcontextprotocol/adcp-go/issues/161)) ([6506f84](https://github.com/adcontextprotocol/adcp-go/commit/6506f844b65321622080df442bff87f75f80b749))
* **adcp:** generate media-buy schema helpers ([85b7411](https://github.com/adcontextprotocol/adcp-go/commit/85b7411c82b4f6bd33cb61d23399d4df4bb4acd5))
* **adcp:** generate optimization metric enum helpers ([#231](https://github.com/adcontextprotocol/adcp-go/issues/231)) ([13aa257](https://github.com/adcontextprotocol/adcp-go/commit/13aa257c49c6e5202947d6bdfa54e25d665f1874))
* **adcp:** generate typed response union interfaces ([4972e2b](https://github.com/adcontextprotocol/adcp-go/commit/4972e2b0ac8643f2f4f116d41d414c8e5693d113)), closes [#176](https://github.com/adcontextprotocol/adcp-go/issues/176)
* **adcp:** guard inline schema closure policy ([ddc3cc6](https://github.com/adcontextprotocol/adcp-go/commit/ddc3cc6b85a76187e123f2c8c44d07d24c9272f7)), closes [#298](https://github.com/adcontextprotocol/adcp-go/issues/298)
* **adcp:** harden schema generator for 3.1 refs ([#309](https://github.com/adcontextprotocol/adcp-go/issues/309)) ([5fe2ab4](https://github.com/adcontextprotocol/adcp-go/commit/5fe2ab43046b5fd8289c96089f57c9f8207f6e47))
* **adcp:** preserve enum aliases in generated fields ([40c8fc7](https://github.com/adcontextprotocol/adcp-go/commit/40c8fc714216c694e5756f4932831bcad83f5426)), closes [#262](https://github.com/adcontextprotocol/adcp-go/issues/262)
* **adcp:** preserve optional numeric zero values ([#223](https://github.com/adcontextprotocol/adcp-go/issues/223)) ([2fec145](https://github.com/adcontextprotocol/adcp-go/commit/2fec1457bba3c2148156aae781abcb774e0bbb4e))
* **adcp:** preserve package request zero values ([0806019](https://github.com/adcontextprotocol/adcp-go/commit/080601954fcabd1791ac236dea0b193c450d5d2a))
* **adcp:** report generated any coverage ([2db0e16](https://github.com/adcontextprotocol/adcp-go/commit/2db0e16a2551751cdb2ed6c3e4303a0692e26929))
* **adcp:** type account setup and creative messaging ([72fa722](https://github.com/adcontextprotocol/adcp-go/commit/72fa722fdf1914f9616ba45409a2fea7e58dc166))
* **adcp:** type capabilities response ([#158](https://github.com/adcontextprotocol/adcp-go/issues/158)) ([b3e69eb](https://github.com/adcontextprotocol/adcp-go/commit/b3e69eb62caf0aa3182032485ae3c96a0fc063ef))
* **adcp:** type card and provenance refs ([#171](https://github.com/adcontextprotocol/adcp-go/issues/171)) ([cb2c447](https://github.com/adcontextprotocol/adcp-go/commit/cb2c447e5843ba8dffcd4e2ced81b4cb43be3e0a))
* **adcp:** type closed generated inline refs ([#168](https://github.com/adcontextprotocol/adcp-go/issues/168)) ([b461f07](https://github.com/adcontextprotocol/adcp-go/commit/b461f079709c43669339c396dd3969da7e50cc6e))
* **adcp:** type compliance policy and event inline fields ([dda1db9](https://github.com/adcontextprotocol/adcp-go/commit/dda1db96e5a2272dd21408f8514fc5b0e94072db))
* **adcp:** type delivery and product inline refs ([#170](https://github.com/adcontextprotocol/adcp-go/issues/170)) ([c39f417](https://github.com/adcontextprotocol/adcp-go/commit/c39f4173b6272d5c4d794be257597f51609034ee))
* **adcp:** type delivery reporting request refs ([564a6eb](https://github.com/adcontextprotocol/adcp-go/commit/564a6eba3bbffe46f13dfb2334afb9ecbafeef46))
* **adcp:** type forced test controller directives ([4fd1d6e](https://github.com/adcontextprotocol/adcp-go/commit/4fd1d6e563de76a350c3640655fa2a374f6dbd9b)), closes [#259](https://github.com/adcontextprotocol/adcp-go/issues/259)
* **adcp:** type generated core refs ([#156](https://github.com/adcontextprotocol/adcp-go/issues/156)) ([0e1b8a4](https://github.com/adcontextprotocol/adcp-go/commit/0e1b8a4a96026a8e5034d98a8ac70240feddca19))
* **adcp:** type generated forecast and creative refs ([#160](https://github.com/adcontextprotocol/adcp-go/issues/160)) ([7ad3ca7](https://github.com/adcontextprotocol/adcp-go/commit/7ad3ca793e6f5347787991a57d5fb06572b60894))
* **adcp:** type get products incomplete ([#297](https://github.com/adcontextprotocol/adcp-go/issues/297)) ([2bd7b84](https://github.com/adcontextprotocol/adcp-go/commit/2bd7b8406de6ff14a313689f80d200cb4d48bf3d))
* **adcp:** type get products refinement items ([f8acf1a](https://github.com/adcontextprotocol/adcp-go/commit/f8acf1ad1bf512e63eb3dd314d3bfbe9fbf5c9f0)), closes [#176](https://github.com/adcontextprotocol/adcp-go/issues/176)
* **adcp:** type governance conditions ([19ac77e](https://github.com/adcontextprotocol/adcp-go/commit/19ac77ee0685198491365dd6310b1bee12533cbd))
* **adcp:** type governance delivery metrics ([#288](https://github.com/adcontextprotocol/adcp-go/issues/288)) ([c224c04](https://github.com/adcontextprotocol/adcp-go/commit/c224c04829f92b078adc5a80a5ece5059456eaf5))
* **adcp:** type governance findings ([#300](https://github.com/adcontextprotocol/adcp-go/issues/300)) ([24b8a62](https://github.com/adcontextprotocol/adcp-go/commit/24b8a6265d7d4bd384069952918077fc0ec42040))
* **adcp:** type inline feedback and delivery fields ([4498a15](https://github.com/adcontextprotocol/adcp-go/commit/4498a1519dea95afa1d7ea6b45667a67ab509c65))
* **adcp:** type inline sort and artifact pagination ([3ff2a02](https://github.com/adcontextprotocol/adcp-go/commit/3ff2a0264a71b098d4fe07d1b20726c43d638510))
* **adcp:** type media buy acceptance webhooks ([cf02c97](https://github.com/adcontextprotocol/adcp-go/commit/cf02c97b6129a1523bfd607da46484ed1551f58b))
* **adcp:** type media buy status filter unions ([#179](https://github.com/adcontextprotocol/adcp-go/issues/179)) ([c5e2b2f](https://github.com/adcontextprotocol/adcp-go/commit/c5e2b2f1f10a304decbf37e0947e7ff3db99e60d))
* **adcp:** type media-buy seller follow-ups ([9621ce8](https://github.com/adcontextprotocol/adcp-go/commit/9621ce8a78ffba66dc6073487bc1fa49799a5c33))
* **adcp:** type more closed inline refs ([#169](https://github.com/adcontextprotocol/adcp-go/issues/169)) ([183f736](https://github.com/adcontextprotocol/adcp-go/commit/183f736776c513438960d338f9a6909a57683003))
* **adcp:** type optimization goal targets ([bc43e2e](https://github.com/adcontextprotocol/adcp-go/commit/bc43e2e23a03e5399b1e34f0c7a46fc10c3a2cea))
* **adcp:** type optimization goals ([c71fd73](https://github.com/adcontextprotocol/adcp-go/commit/c71fd7396493d22c583e9c3061ec319ec36f63f4))
* **adcp:** type plan audit logs ([eb055f6](https://github.com/adcontextprotocol/adcp-go/commit/eb055f602edd1325809326570261c4858c6f0534))
* **adcp:** type policy entry exemplars ([#295](https://github.com/adcontextprotocol/adcp-go/issues/295)) ([86c8912](https://github.com/adcontextprotocol/adcp-go/commit/86c89129007c42bdfa88dfa8e798b30d4e85c48d))
* **adcp:** type preview creative request items ([250f2ce](https://github.com/adcontextprotocol/adcp-go/commit/250f2ceb02380dfc27e7cd9dd3c36ba92bfd94f3)), closes [#259](https://github.com/adcontextprotocol/adcp-go/issues/259)
* **adcp:** type product filters ([4486297](https://github.com/adcontextprotocol/adcp-go/commit/44862974af35bea645924573855c081c00404e54))
* **adcp:** type product reference fields ([#159](https://github.com/adcontextprotocol/adcp-go/issues/159)) ([0a87533](https://github.com/adcontextprotocol/adcp-go/commit/0a87533b86eca5ef490ce1cbb70fcc9326b7a2c3))
* **adcp:** type proposal and installment refs ([a7e176e](https://github.com/adcontextprotocol/adcp-go/commit/a7e176ee8f9416568ee956f95b5eab61beb2560c))
* **adcp:** type report plan outcome delivery ([#290](https://github.com/adcontextprotocol/adcp-go/issues/290)) ([c210b87](https://github.com/adcontextprotocol/adcp-go/commit/c210b871f84f46c3ea9427dfe466b95daece2344))
* **adcp:** type report plan outcome error ([#292](https://github.com/adcontextprotocol/adcp-go/issues/292)) ([9080637](https://github.com/adcontextprotocol/adcp-go/commit/9080637246377d01e21ea61ac0f9fd15545eb576))
* **adcp:** type report plan outcome seller response ([0062e21](https://github.com/adcontextprotocol/adcp-go/commit/0062e21c06a3437c32c09f096ffe70b6464d2e4c)), closes [#259](https://github.com/adcontextprotocol/adcp-go/issues/259)
* **adcp:** type report plan outcome summary ([#293](https://github.com/adcontextprotocol/adcp-go/issues/293)) ([787f3ce](https://github.com/adcontextprotocol/adcp-go/commit/787f3ce399497d03e016d07f8cdb916e93a28e54))
* **adcp:** type sync governance account results ([26e10b7](https://github.com/adcontextprotocol/adcp-go/commit/26e10b730d013ca48e66abcfe951b35a6c676841)), closes [#259](https://github.com/adcontextprotocol/adcp-go/issues/259)
* **adcp:** type sync plans response ([#299](https://github.com/adcontextprotocol/adcp-go/issues/299)) ([44a4d84](https://github.com/adcontextprotocol/adcp-go/commit/44a4d84fbdf24757482979cb838f360f1de41e0a))
* **adcp:** type targeting geo proximity ([9364c22](https://github.com/adcontextprotocol/adcp-go/commit/9364c22e185ddb6859ec383a585630ab6b482f18))
* **adcp:** type user match UIDs and format macros ([f8ac306](https://github.com/adcontextprotocol/adcp-go/commit/f8ac30636f25e933ea6166bf5eb50650c79a8e94))
* **adcp:** update schemas to 3.1.0-rc.4 ([e757ed0](https://github.com/adcontextprotocol/adcp-go/commit/e757ed07f6f82ef505d7fc7d02ea6958bfc47cd6))
* **adcp:** validate cross-type inline hints ([53a5e53](https://github.com/adcontextprotocol/adcp-go/commit/53a5e53bc00442e844ce868620f5b05664a9eb32)), closes [#264](https://github.com/adcontextprotocol/adcp-go/issues/264)
* **adcp:** validate flattened signal unions ([fdf0c62](https://github.com/adcontextprotocol/adcp-go/commit/fdf0c622ba825dc937e9b771b3141b6612b58d9d)), closes [#278](https://github.com/adcontextprotocol/adcp-go/issues/278)
* **codegen:** eliminate unreviewed generated any baseline ([04c066b](https://github.com/adcontextprotocol/adcp-go/commit/04c066bb8797118be46802548b3fe7a710612560))
* **schemas:** manifest-driven sync of canonical agent skills ([#100](https://github.com/adcontextprotocol/adcp-go/issues/100)) ([b8882ac](https://github.com/adcontextprotocol/adcp-go/commit/b8882ac5e67f0b1b42e73543fc6e9f0015bf6224))
* **signing:** default replay store + NewSignedHTTPClient preset ([#88](https://github.com/adcontextprotocol/adcp-go/issues/88)) ([723edc2](https://github.com/adcontextprotocol/adcp-go/commit/723edc2358172116cf8548bab05fe29ff6c85aec))
* **targeting:** extract audience membership into audience.Service ([8e836d1](https://github.com/adcontextprotocol/adcp-go/commit/8e836d1cb7792fe230a35799c2ff32816fcc2a6f))
* **targeting:** extract fcap into Service + Valkey 9 + glide ([61cb66a](https://github.com/adcontextprotocol/adcp-go/commit/61cb66a9ea8bf55587ca1b8df366808380b0c176))
* **tmp:** adopt seller_agent_url on identity match, regen schemas to latest ([20ffd2b](https://github.com/adcontextprotocol/adcp-go/commit/20ffd2b674c83934cada3f520c1e63d69d7dcd4f))
* **tmp:** adopt seller_agent_url on identity match, regen schemas to latest ([c3fb813](https://github.com/adcontextprotocol/adcp-go/commit/c3fb81342668c16d3a8dcf063361cd7b4278ae7c))
* **tmp:** Ed25519 request signing + HPKE TMPX exposure tokens ([c996655](https://github.com/adcontextprotocol/adcp-go/commit/c9966552b7c87e056a61c3d0038cc3d5c0ae8325))
* **tmproto:** sync 3.1.0-rc.3 schemas ([718b29f](https://github.com/adcontextprotocol/adcp-go/commit/718b29f78b6dc4a6ea8013bbae6df838f9f16119))


### Bug Fixes

* **adcp:** clarify version and serve window edges ([f3b9e07](https://github.com/adcontextprotocol/adcp-go/commit/f3b9e07592908527efa5b9218d9434ba062c3748))
* **adcp:** drift-check account setup schema shape ([544133a](https://github.com/adcontextprotocol/adcp-go/commit/544133a6d4171caa61fc3fddfb3d71b30590badb))
* **adcp:** guard custom wire field allowances ([0d3c026](https://github.com/adcontextprotocol/adcp-go/commit/0d3c026a07537cb4102b14a4c0406c54409f1979)), closes [#303](https://github.com/adcontextprotocol/adcp-go/issues/303)
* **adcp:** harden 3.1 follow-up edges ([024f118](https://github.com/adcontextprotocol/adcp-go/commit/024f118fea24c2ec664ba00c6338b241240cfd3d))
* **adcp:** improve rc4 generated signal docs ([0bdba88](https://github.com/adcontextprotocol/adcp-go/commit/0bdba887c9b2d1df3638a8461064d2b82cbe05db))
* **adcp:** keep enum handling forward compatible ([#187](https://github.com/adcontextprotocol/adcp-go/issues/187)) ([4bd5c24](https://github.com/adcontextprotocol/adcp-go/commit/4bd5c24b6fdbe650b775f6d268440784bceef182))
* **adcp:** narrow optimization target tool schema ([#222](https://github.com/adcontextprotocol/adcp-go/issues/222)) ([3ab5d98](https://github.com/adcontextprotocol/adcp-go/commit/3ab5d98ba59401178b63a3f3ff08178328b9a0a6))
* **adcp:** preserve CTA acronym casing ([ce5b3ea](https://github.com/adcontextprotocol/adcp-go/commit/ce5b3ea646043584633182697e407a526f95589d))
* **adcp:** stamp create media buy response metadata ([#250](https://github.com/adcontextprotocol/adcp-go/issues/250)) ([e62da42](https://github.com/adcontextprotocol/adcp-go/commit/e62da42937c8fcc73da7f2c69c57fd0858b6ba16))
* **schemas:** preserve lint tests during bundle sync ([#248](https://github.com/adcontextprotocol/adcp-go/issues/248)) ([6491827](https://github.com/adcontextprotocol/adcp-go/commit/64918278fe7e91d17014660a107de62784c89986))

## 1.0.0 (2026-04-22)


### Features

* ADCP 3.0 collection domain, schema-generated types, Register API ([0be468e](https://github.com/adcontextprotocol/adcp-go/commit/0be468e5307e43471d243c89da155f5465cf2836))
* ADCP 3.0 collection domain, schema-generated types, Register API ([dd7ba67](https://github.com/adcontextprotocol/adcp-go/commit/dd7ba67074b701177e6fc30faff21edb69d070f1))
* AdCP 3.0 webhook support (signing + idempotency) ([79156f8](https://github.com/adcontextprotocol/adcp-go/commit/79156f880560325dd500f3af1b5bdb02b7fdf00f))
* AdCP 3.0-rc.4 governance plan types + Annex III validator ([50047ca](https://github.com/adcontextprotocol/adcp-go/commit/50047caab296cc7d115a75229cd4019f53b38bba))
* AdCP 3.0-rc.4 governance plan types + Annex III validator ([4a6a510](https://github.com/adcontextprotocol/adcp-go/commit/4a6a5106697a544ddd02c7917b5c50830a3c62ae))
* adcp/ package + skills for Go agent generation ([c28bd27](https://github.com/adcontextprotocol/adcp-go/commit/c28bd27a224c6e0b739e3dd541a9ea10e96ea2f5))
* adcp/idempotency package for AdCP idempotency_key ([b14d757](https://github.com/adcontextprotocol/adcp-go/commit/b14d7577e0d88985b4074ab4581a8b5791b316cf))
* adcp/idempotency package for AdCP idempotency_key ([418a3bb](https://github.com/adcontextprotocol/adcp-go/commit/418a3bb4908d77888822d25df5d030e174c8a856))
* **adcp:** type 3.0 capabilities + require idempotency replay TTL ([fb56992](https://github.com/adcontextprotocol/adcp-go/commit/fb56992fe3feedd732b67f35f447997360d71d55))
* **adcp:** type 3.0 capabilities + require idempotency replay TTL ([94d0bdd](https://github.com/adcontextprotocol/adcp-go/commit/94d0bddf61a44d6ba925a8c060762dd2fba2b1d9))
* add adcp/ package for building MCP-based AdCP agents in Go ([0c6e05d](https://github.com/adcontextprotocol/adcp-go/commit/0c6e05dae2fc8a269e9689dbeb11f17d341e567f)), closes [#26](https://github.com/adcontextprotocol/adcp-go/issues/26)
* creative 5/6 — fix preview_creative manifest handling ([c3e1926](https://github.com/adcontextprotocol/adcp-go/commit/c3e1926ba4aef3e17e884e61731e963c1c497c0a))
* fetch schemas from /protocol/{version}.tgz bundle ([48543a3](https://github.com/adcontextprotocol/adcp-go/commit/48543a3bc2db9ee05f152441e78aa923cf1244f5))
* fetch schemas from /protocol/{version}.tgz bundle ([586806e](https://github.com/adcontextprotocol/adcp-go/commit/586806e1acd36946f73b2c1d227173c48812c909)), closes [#40](https://github.com/adcontextprotocol/adcp-go/issues/40)
* gen-seller 9/9, retail 9/9 — all seller-type skills validated ([4251121](https://github.com/adcontextprotocol/adcp-go/commit/42511217c86e2df3f66575a15b488dcbca0a8373))
* generate TMP types from upstream schemas ([5b74704](https://github.com/adcontextprotocol/adcp-go/commit/5b74704fb591997fe9928e4d57cff8b6536094e9))
* optional Sigstore verification of protocol bundle ([1179180](https://github.com/adcontextprotocol/adcp-go/commit/1179180c706dcca22038442d771386bb6f3cbbf0))
* **pricing:** per_unit + custom vendor pricing variants (3.0 GA) ([9840c1c](https://github.com/adcontextprotocol/adcp-go/commit/9840c1c7375dfce363c028d4eccd11a20781b274))
* **pricing:** support per_unit + custom vendor pricing variants (3.0 GA) ([5011e62](https://github.com/adcontextprotocol/adcp-go/commit/5011e62160ecbd2db6f2271db340650b68aaa512))
* RFC 9421 request signing (AdCP 3.0 optional profile) ([ec8cdb4](https://github.com/adcontextprotocol/adcp-go/commit/ec8cdb4b12092e9dfc70ab6695d502426d987ffd)), closes [#43](https://github.com/adcontextprotocol/adcp-go/issues/43)
* schema-generated ProviderRegistration and ProviderStatus ([0b53b0f](https://github.com/adcontextprotocol/adcp-go/commit/0b53b0f668bc9790c4397597dbfced613e180202))
* **signing:** RFC 9421 request signing (closes [#43](https://github.com/adcontextprotocol/adcp-go/issues/43)) ([aec4f4e](https://github.com/adcontextprotocol/adcp-go/commit/aec4f4e76bc30c5e5e32c726ffbd5b07b46af897))
* **signing:** tri-state VerifyRequest + JWK.Public + MIGRATION.md ([fc982f4](https://github.com/adcontextprotocol/adcp-go/commit/fc982f49054d00938a0e9cc94f75c515815f1251))
* **signing:** tri-state VerifyRequest, JWK.Public, MIGRATION guide ([2131b07](https://github.com/adcontextprotocol/adcp-go/commit/2131b07edc45d34c5e6eda7909a287d5b467737c))
* Sigstore verification + TMP multi-identity migration ([189799f](https://github.com/adcontextprotocol/adcp-go/commit/189799f197336e7e72b6046165b11429a378f38d))
* TMPX exposure tokens and country-partitioned identity ([38a3a77](https://github.com/adcontextprotocol/adcp-go/commit/38a3a77ad42f2b7048ea194a5ea34dd928afd92e))
* TMPX exposure tokens, country-partitioned identity, spec alignment ([0d746f2](https://github.com/adcontextprotocol/adcp-go/commit/0d746f25a454f096fc1ff65458444b3929867bea))
* typed response builders for all tools, strengthen README ([2157a87](https://github.com/adcontextprotocol/adcp-go/commit/2157a87a8ea0a7819e6d3cc05292289774aa5ca7))
* upstream refresh — capability blocks, error codes, anti-downgrade ([e88218a](https://github.com/adcontextprotocol/adcp-go/commit/e88218a69b60d7708c973fcb12e8b655f36ed604))
* upstream refresh — capability blocks, error codes, anti-downgrade check ([461d692](https://github.com/adcontextprotocol/adcp-go/commit/461d6924f31ae8ecb6fd2eef6e3611c96761b9af))
* **webhook:** AdCP 3.0 webhook support (signing + idempotency) ([a36baa7](https://github.com/adcontextprotocol/adcp-go/commit/a36baa77f705ecef8940b865351bec102aeed806))


### Bug Fixes

* **adcp:** rename capability-block AttributionWindow → AttributionWindowOption ([2f0ca4f](https://github.com/adcontextprotocol/adcp-go/commit/2f0ca4f7135d9d661fa1d5eafa7c375e9ffee2c1))
* address PR [#27](https://github.com/adcontextprotocol/adcp-go/issues/27) review comments ([0601c70](https://github.com/adcontextprotocol/adcp-go/commit/0601c7098a632791486ae0f072a8036b62428d03))
* address PR [#27](https://github.com/adcontextprotocol/adcp-go/issues/27) review comments on addtool.go ([99c057f](https://github.com/adcontextprotocol/adcp-go/commit/99c057f3d1e2bfaf843922d3bfff6720612d83cb))
* address PR review feedback — trim tests, derive go version, fix nil guards ([2292653](https://github.com/adcontextprotocol/adcp-go/commit/229265367639bfd8526c5e5938f3a8dd353839ab))
* address review feedback on testify migration ([f120e37](https://github.com/adcontextprotocol/adcp-go/commit/f120e37dc3cc7c3d4607d997d2631b308f5155dc))
* drop sync_creatives dual-key, fix status enum per adcp-client 4.25.0 ([c8d46b4](https://github.com/adcontextprotocol/adcp-go/commit/c8d46b4f4cebb84179eea8f7d2e3d59c754febaa))
* harden review findings from expert pass ([f292ca3](https://github.com/adcontextprotocol/adcp-go/commit/f292ca31d280083329352141a0cfefc1687ea494))
* harden review findings from expert pass ([593c26d](https://github.com/adcontextprotocol/adcp-go/commit/593c26d0c19f94b78683f6fd71a02bb9a361e09a))
* remove delivery dual-key per adcp[#2056](https://github.com/adcontextprotocol/adcp-go/issues/2056) resolution ([3f957be](https://github.com/adcontextprotocol/adcp-go/commit/3f957be9960288574745a33a03196eeea14572ce))
* **signing:** harden against security review defense-in-depth findings ([bfaf76f](https://github.com/adcontextprotocol/adcp-go/commit/bfaf76f90564b8e700bc538cd1118d61baa86256))
* **signing:** harden parser against edge-case conformance vectors ([#56](https://github.com/adcontextprotocol/adcp-go/issues/56)) ([93d4c11](https://github.com/adcontextprotocol/adcp-go/commit/93d4c111d1ece2a75c513eae20737e3acc154d2d))
