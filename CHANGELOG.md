# Changelog

All notable changes to this package are documented in this file.
The format follows Keep a Changelog, and versions follow semantic versioning.

## [Unreleased]

- Honest-limit elimination (SCRAM + pipelining/pooling +
  persistent outbox): SCRAM-SHA-256 client (RFC 5802/7677,
  gs2 `n,,`, PBKDF2-HMAC-SHA256, iteration count bounded to
  4096..600000, server-final verifier required) for SMTP AUTH
  and IMAP AUTHENTICATE, preferred by `auth: auto` over
  PLAIN/LOGIN/CRAM-MD5 and by IMAP `auto` over LOGIN; pure
  helpers `scram_client_first` / `scram_client_final` /
  `scram_verify_server_final` / `hmac_sha256` /
  `pbkdf2_hmac_sha256`. SMTP PIPELINING for the MAIL/RCPT
  envelope group when advertised (replies drained in order
  on failure, DATA never pipelined, no-partial-send outcome
  semantics unchanged), a per-config-identity connection
  pool (`smtp_pool_new` / `checkout` / `checkin` / `close`,
  NOOP health check, credential-fingerprinted pool key), and
  a persistent file outbox (`outbox_enqueue` / `drain` /
  `recover` / `list` / `read`): rendered+DKIM-signed MIME
  stored SHA-256-checked, claim by atomic rename, accepted
  deletes, retryable requeues with attempts+1, permanent
  parks `.dead`, ambiguous and crashed claims park
  `.ambiguous` and are never auto-retried. Mocks learned
  SCRAM-SHA-256 (and PIPELINING on SMTP) for live interop.
  149 tests declared in source (146 in tests.blood + 3 in
  fuzz_tests.blood), 11 new. Still open, unchanged: DKIM
  verify is one signature against a caller key (no DNS/SPF/
  DMARC), IMAP has no CONDSTORE/QRESYNC/SORT/THREAD/quota/
  ACL/partial-FETCH, no SASLprep, no SCRAM-PLUS channel
  binding, outbox is unencrypted at rest with no scheduled
  retry.

- QC siklus 2 (rebase ke main, pohon lama dibuang): the
  hardening snapshot had been applied as an old tree over
  main, silently reverting the diff4/diff5 fixes (checked
  ENVELOPE parser, bracketed IP-literal hosts, FWS around
  the `c=`/`q=` slash, outcome-cause wrapping, malformed
  BODYSTRUCTURE refusal) and dropping their six named
  tests. This tree is main plus only the genuine audit
  hardening (absent-singleton oversigning, fail-closed
  relaxed DMARC alignment, PREAUTH refusal, incremental
  IMAP scan, ERR-003 UTF-8 helpers, pinned CI), with all
  six tests restored alongside the three audit tests.
  Breaking: the pure `dkim_canonicalize_body` /
  `dkim_canonicalize_header` helpers now take the closed
  `DkimCanonMode` enum instead of a mode string; parse
  caller text with `dkim_canon_mode`, where an unknown
  mode is a non-retryable `validation:` error on every
  path (parser, sign `c=`, verify `c=`) instead of being
  guessed as `simple` or `relaxed`. One named negative
  test (`negative qc2 ...`); 138 tests declared in source
  (135 in tests.blood + 3 in fuzz_tests.blood).

- Audit hardening (bloodstack-mail tickets + PREAUTH): default
  DKIM `h=` now names Cc/Reply-To and the other singletons even
  when absent, so injecting one in transit breaks the signature;
  relaxed DMARC alignment is fail-closed (direct subdomain
  relationship only, known public suffixes never align) instead
  of the last-two-labels approximation that aligned different
  organizations under `co.uk`-style suffixes; a PREAUTH greeting
  is refused at connect unless `allow_preauth` is set and mailbox
  commands require an authenticated known user, closing the
  PREAUTH skip-login path; IMAP response extraction is
  incremental across chunks (O(N), not O(N^2) rescans of a
  trickled literal). Breaking: sibling-subdomain DKIM alignment
  no longer reports aligned, and PREAUTH servers need the
  explicit opt-in to connect at all.

- NOTICE landed: third-party attribution for the declared tls / tls.io / tls.awslc dependencies (pinned anomalyco/blood v0.0.28, MIT, Copyright (c) 2026 Anomaly; tls.awslc FFI to host AWS-LC, not vendored). Pre-tag NOTICE blocker closed.

## [0.2.0] - 2027-01-01

- Surface honesty: not Shipped / not production-ready; NOTICE absent (tracked, pre-tag blocker); test count labelled 134 declared (131 + 3 fuzz, 10 env-gated live), no passed count claimed. Historical r4-era "105 tests" entry below is history, not the current count.
- Differential residual fixes (diff5): new additive
  `imap_parse_envelope_checked` fails closed on malformed
  ENVELOPE input (missing item, field count other than ten,
  unterminated quote, unbalanced parentheses, atom scalars,
  misshapen address entries) as a `protocol:`/`budget:` error
  instead of the unchecked parser's empty/partial `Envelope`
  (legacy unchecked behaviour unchanged -- API decision:
  additive checked variant, no breaking change). Bracketed
  IP-literal config hosts (`[::1]`, `[127.0.0.1]`) are now
  accepted by SMTP/IMAP config validation and read as the
  same host by the loopback/plain-credential gate, address
  resolution and the TLS server name, matching
  `is_valid_hostname`/`is_loopback_host`; brackets around a
  DNS name stay invalid. An externally produced DKIM
  signature carrying `q= dns / txt` (FWS around the slash)
  is now covered by a verify test. Three named negative
  tests (`negative diff5 ...`).
- Envelope/outcome/ENVELOPE invariants (previously undocumented
  here): the SMTP envelope is deduplicated case-insensitively
  (`envelope_recipients`, first occurrence wins, shared by the
  mock dialogue and the real send path), so a mailbox in both
  To and Bcc gets one `RCPT TO` while headers still render
  every listed address and Bcc stays envelope-only. The
  `SendOutcome` constructors enforce their invariant (accepted
  is exactly 250, rejected exactly 4xx/5xx, anything else
  ambiguous; a struct-literal outcome contradicting its kind
  is a protocol error in the legacy wrapper, and stage/
  message-id/cause cannot inject a second log line). IMAP
  ENVELOPE group start/end markers and other hostless entries
  are not mailboxes and never surface as invented recipients.
  Differential residual fixes: DKIM `c=`/`q=` values with FWS
  around the slash (`relaxed / simple`, `dns / txt`) are
  accepted per the RFC 6376 grammar instead of refused; the
  pure `dkim_canonicalize_*` helpers fall back to `simple`
  (the RFC default) for an unknown mode instead of silently
  applying whitespace-destroying `relaxed`; a `not_sent`
  outcome cause without a category prefix is wrapped as
  `transport:` by the legacy wrapper, so every returned error
  stays classifiable by `mail_error_category`;
  `imap_parse_structure_checked` reports a malformed
  BODYSTRUCTURE (unbalanced parentheses, unterminated quote,
  trailing data) as a `protocol:` error instead of an empty
  part list. Three named negative tests (`negative diff4 ...`),
  including DATA dot-stuffing and plain-credential gate
  controls. Breaking: malformed BODYSTRUCTURE input that
  previously read as zero parts now errors in the checked
  parser (the unchecked parser still returns an empty list).

- Wave24 High IMAP + P0 lama (breaking where noted): SEARCH
  criteria validation is escape-aware and refuses malformed
  quoted-string escapes, so an escaped quote cannot hide a
  `{n}` literal marker from the validator while the server
  waits for literal bytes (session desync); flag validation is
  an atom allowlist (single leading backslash for system flags,
  printable ASCII minus atom-specials), so CTL/TAB/CR/LF/DEL,
  non-ASCII and non-leading backslashes never reach the wire
  through the pure builders. `aligned_from` is now STRICT
  (From domain equals `d=` exactly, one trailing root dot
  normalized) instead of the two-label relaxed heuristic that
  aligned different organizations under multi-label public
  suffixes (`victim.co.uk` vs `attacker.co.uk`); the
  `strict=false` helper remains only as a documented
  heuristic-unsafe approximation, never used by verify.

- Differential residual fixes: IMAP IDLE now treats `* BYE` and
  transport EOF mid-IDLE as terminal (session dead, returns
  promptly instead of polling to the deadline), BYE/BAD
  completions no longer leave the session marked alive, the
  10000-update / 1 MiB cap covers untagged lines before the
  continuation and after DONE, IDLE charges the aggregate
  MailBudget (wire_out/wire_in/stored) like other commands, and
  the IDLE wait is a wall-clock deadline. The MIME boundary scan
  also covers rendered forms (encoded-word headers, base64
  bodies, safe_filename flattening, ASCII filename fallback and
  RFC 2231 percent-encoding), which can create the delimiter
  substring where the raw field does not contain it.
  `classify_data_outcome` with no terminator started is always
  NotSent (a stray code cannot mark a message Accepted),
  validation/config NotSent outcomes are not `retryable`, and an
  unknown outcome kind is a protocol error in the legacy wrapper
  instead of being read as NotSent.

- Audit fixes: DKIM oversigned/absent headers now hash as the
  empty string (RFC 6376 5.4) instead of a synthetic `name:`
  header, so signatures verify at conforming verifiers; RSA
  verification rejects signature representatives `>= modulus`;
  SMTP DATA no longer adds a blank line before the terminator
  (`smtp_data_payload`); multi-byte UTF-8 no longer panics in
  DKIM relaxed canonicalization, `imap_quote`, quoted-string
  parsing or modified-UTF-7 decode.

- Wave6 M4-M6 + M8a minimum, breaking where noted: random MIME
  boundary verification -- the send-path candidate is now scanned
  against the whole message (bodies, subject, addresses, custom
  headers, attachment filename/type/Content-ID and attachment
  base64), caller boundaries occurring anywhere are refused, and
  `boundary_in_message`/`prepare_mime_random_with_id` are public
  (`build_mime`/`prepare_mime` stay deterministic and labelled;
  the send path is random, fail-closed, no deterministic
  fallback). Aggregate `MailBudget` (wire_out/wire_in/stored,
  checked charges, `LimitExceeded(stage, counter, ...)`) threaded
  through SMTP sessions/batches and IMAP sessions, with finite
  config limits (0 rejected, 1 GiB ceiling), batch preflight
  (`mail_budget_check_batch`), IMAP literals over budget refused
  from the header, and an explicit IMAP `response_deadline_ms`
  total deadline (default 600000; replaces read_timeout*20 up to
  3.3 h). Typed `SendOutcome`
  (accepted/rejected/not_sent/ambiguous) via `smtp_send_outcome`,
  `send_outcome` and `send_many_outcomes`: Message-ID generated
  before DATA and returned in every variant, body and terminator
  written separately, EOF/timeout/partial reply after the
  terminator is Ambiguous (session dead, no internal retry,
  reconcile by Message-ID), complete 4xx/5xx is Rejected (552
  permanent), budget refusal before DATA is NotSent; legacy
  `send`/`smtp_send`/`send_many` are lossy wrappers whose
  Ambiguous Err names the Message-ID. M8a grammar minimum:
  strict AUTH LOGIN prompts (unknown/empty/undecodable/reversed
  cancel AUTH with `*` before any password -- breaking for
  servers with nonstandard prompts), second-reply/421 and
  mixed/garbage/four-digit reply grammar locked by tests.
  Five named `wave6 ...` tests (115 total, one env-gated live).

- Wave6 M1-M3 (z21 C01-C03), breaking: STARTTLS upgrade now
  refuses any pre-TLS leftover, decoded buffer or partial UTF-8
  `pending` tail alike (SMTP+IMAP, one helper, before
  ClientHello); IMAP auth is fail-closed on empty/unknown
  capabilities (AUTHENTICATE mechanism must be advertised, LOGIN
  refused when capabilities are unknown, no `auto` fallback, one
  CAPABILITY refresh in `imap_connect`); DKIM RSA signing requires
  `allow_nonconstant_time_rsa` / `dkim_allow_nonconstant_time_rsa`
  acknowledgement (not constant-time), ed25519 recommended and
  ungated, RSA verify ungated. Four named `wave6 ...` tests.

- Library shape for registry listing: removed `entry` from the
  library manifest, declared the smallest true `caps` set (`[.Fs, .Net, .Random]`, covering
  the `tls` dependency grants),
  moved the example program to the `examples/` workspace member, and pinned
  the toolchain in `workspace.blood`.

### Added

- Differential-review hardening r4: IMAP SEARCH criteria with an
  unquoted literal marker (`{n}`/`{n+}`) refused (session-desync /
  next-command-as-literal); flag atoms reject `{`/`]`; Unicode
  line/bidi separators (U+2028/U+2029/U+061C/U+2060/U+00AD/
  U+0085/U+180E/U+206A-206F) rejected in header-bound fields;
  custom headers may not forge Delivered-To/X-Original-To/
  Envelope-*/Apparently-To/Original-/Final-Recipient; duplicate
  attachment Content-ID refused; `redact_secrets` also redacts
  unpadded-base64, base64url and percent-encoded credential
  echoes; `LOCALHOST` resolves via the loopback special case
  (matching the case-insensitive plain-credential check) and the
  SMTP auth path re-checks the plain/loopback gate itself.
  One named negative test (`negative diff r4 ...`); 105 tests declared
  at that point (historical, superseded by later additions — see
  README for the current declared count).
  Breaking: raw SEARCH criteria using literal strings must quote
  the value; messages with duplicate Content-IDs or the newly
  reserved custom headers are refused.

- Differential-review hardening r3: post-AUTH `smtp_send` /
  `smtp_noop` / `smtp_rset` / `smtp_quit` redact server-echoed
  credentials (session keeps a redaction list; config password /
  token stay scrubbed); CRAM-MD5 response blob and bare digest
  redacted from SMTP/IMAP auth errors; DKIM verify refuses
  multiple DKIM-Signature headers and empty (DNS-absent/revoked)
  public keys, new `dmarc_dkim_aligned` strict/relaxed helper
  (relaxed = last-two-labels, no public-suffix list) also used
  for `aligned_from`; `*.localhost` no longer trusted loopback
  for plain credentials; IMAP BODYSTRUCTURE/ENVELOPE total-node
  budget (20000) and 1 MiB FETCH structure/envelope cap;
  attachment and server part filenames flatten Windows-illegal /
  ADS characters, reserved stems with trailing space refused /
  prefixed; `decode_header` caps scanned input at 16 KiB and
  enforces the RFC 2047 75-char encoded-word limit. Five named
  negative tests (`negative diff r3 ...`).
  Breaking: multi-signature mail now errors in `dkim_verify*`
  instead of verifying the first signature; oversized
  encoded-words are left undecoded; plain credentials to
  `*.localhost` are refused; `aligned_from` may now be true
  when d= is a subdomain of the From domain.

- Differential-review hardening r2 (STARTTLS strip, cert
  hostname, SMTP multiline, IMAP literal, MIME folding,
  encoded-word, DKIM identity, address grammar, filename
  traversal, IDN): parameterised `STARTTLS FOO` / `STARTTLS=1`
  no longer read as offered (`has_capability` /
  `imap_has_capability` exact except AUTH/SIZE parameters;
  first-line `AUTH=PLAIN` is no longer dropped); hostnames are
  LDH-only (no underscore/wildcard), all-numeric final labels
  must be a canonical IPv4 address (no `127.1` / `0177.0.0.1` /
  `2130706433` inet_aton shorthand), IPv6 literals are strict,
  and `xn--` labels must punycode-decode to a non-ASCII label
  without bidi/dot/slash lookalikes (IDN TLDs such as
  `xn--p1ai` are now accepted in addresses); `parse_address`
  parses exactly one mailbox (second addr-spec, group, comment
  or route in the name position refused; quoted-string strictly
  validated, single-pass unescape) and `format_address` strips
  mailbox framing from the email field; long recipient lists
  fold between mailboxes (a folded encoded-word name no longer
  lets the To/Cc line exceed 998 octets); `decode_header`
  accepts a charset `*language` suffix and refuses payloads
  carrying space/`?`/controls/non-ASCII; IMAP literal markers
  on continuation/tagged lines and `{n+}` are an immediate
  `BAD`, bare CR/LF/control/bidi outside literals is `BAD`
  (greeting included, exact `* OK`/`* PREAUTH` tokens),
  `{0000000005}` is 5 not an overflow, IDLE updates get the
  same framing check; ENVELOPE mailbox/host must form one
  valid addr-spec and names are quoted on output; percent-
  encoded dot/slash/backslash filenames are refused outbound
  and flattened inbound, `;` is flattened in filenames; DKIM
  signing requires the domain shape verify accepts, a
  single-label selector, and an identity inside d= with a
  dot-atom local part (verify likewise). Nine named negative
  tests (`negative diff r2 ...`).
  Breaking: underscore hostnames/HELO/TLS names, non-canonical
  IPv4 shorthand, malformed `xn--` labels, comment/group/
  multi-mailbox `parse_address` input, dotted DKIM selectors,
  single-label DKIM domains, and identities outside d= are
  now refused; long To/Cc headers fold between mailboxes.

- Differential-review hardening (header folding/encoded-word,
  DKIM canonicalization, MIME nested boundary, SMTP
  pipelining/smuggling, IMAP literal/tag, OAuth error leak):
  encoded-word display names encoded whole; long-token header
  values encoded-word folded and long Content-Disposition /
  DKIM-Signature headers folded under the 998-octet line limit;
  attachment Content-Type parts capped at 64 chars; pure
  SMTP/IMAP command builders strip command-breaking bytes;
  unsolicited buffered SMTP reply data is a desync error and a
  stale/garbage IMAP line is `BAD`; `redact_secrets` scrubs
  password/token/SASL-blob echoes from server error text on the
  mock, connect, send, and IMAP auth paths; space-bearing
  bearer tokens and <8-byte CRAM-MD5 challenges refused; DKIM
  verify refuses bare CR/LF, malformed/leading-continuation/
  space-before-colon header lines and multiple From, future
  `t=` is invalid, `i=` needs exactly one `@`, alignment parses
  the From addr-spec, folded `b=` verifies, signing refuses
  expires<timestamp, multiple From, and oversized `h=` lists.
  Nine named negative tests (`negative diff ...`), suite 90/90.

- Blocker audit (TLS seed / header injection / SMTP caps /
  timeouts): TLS seed entropy must carry at least 8 distinct
  bytes; tab rejected in Date, username/token and DKIM identity,
  DKIM domain/selector/identity strictly validated in
  `dkim_sign`, `stable_message_id` never emits a caller-supplied
  CRLF/NUL domain, `parse_address` rejects tab; contradictory
  duplicate `SIZE`, parameterised `STARTTLS`/`8BITMIME` and
  malformed caps are errors validated before STARTTLS/AUTH, and
  `SIZE=<n>` is enforced; read/write/TLS-handshake timeouts are
  wall-clock deadlines and the SMTP/IMAP total reply deadline
  caps each chunk wait at the remaining budget. Negative tests
  for each, plus an env-gated trickle-peer deadline test.

- Lane-mail hardening (wave-3 follow-up): send-path Message-ID and
  MIME boundary from fresh OS entropy, fail-closed
  (`prepare_mime_random`, `boundary_from_entropy`,
  `message_id_from_entropy`); strict per-field validation (real
  RFC 5322 Date, `<dot-atom@domain>` Message-ID, RFC 2046 bchar
  boundary, hostname/IP-literal host/HELO/TLS-name, Content-ID);
  SMTP reply framing CRLF-only with control/bidi rejection and
  enhanced-code class agreement; IMAP literal-length overflow
  sentinel, exact `* BYE` token, tagged BAD/unknown kills the
  session; every returned error carries a taxonomy category
  prefix, plus `classify_imap_failure` retry classification.
  Negative tests for each.

- Wave-2 hardening (mail lane): strict SMTP reply framing (one
  reply consumed, extra pre-STARTTLS data rejected, mixed-code /
  continuation errors), UTF-8 transport decoding that carries
  split scalars and errors on invalid bytes instead of dropping
  chunks, plain-mode credentials loopback-only
  (`allow_insecure_plain`), no OAuth2-to-password downgrade
  (`allow_password_fallback`), MIME boundary collision checks,
  wire-size/count budgets, header folding + 75-char encoded-words,
  RFC 2231 filenames, reserved/bidi/tab header rejection, IMAP
  APPEND continuation requirement, desync sessions marked dead,
  BODYSTRUCTURE depth/part caps, IDLE update caps, strict
  seq-set/SEARCH builders, PREAUTH identity gate, DKIM strict
  tags/alignment/expiry/oversigning/RSA-OID validation, error
  taxonomy prefixes, and negative tests for each.

- Hardened transport and message building: the TLS handshake seed
  is fresh operating-system entropy per connection, refused when
  unavailable; header injection (CR, LF, NUL and other control
  bytes) is rejected on every header-bound field, including
  display names, Date, Message-ID, custom headers and attachment
  headers; EHLO extensions (STARTTLS, AUTH mechanisms, SIZE,
  8BITMIME) are parsed and enforced before MAIL FROM; and
  connect, read and write timeouts are configurable on both
  configs (`connect_timeout_ms`, `read_timeout_ms`,
  `write_timeout_ms`), with negative tests for each.
- IMAP client: LOGIN, CAPABILITY, LIST, SELECT/EXAMINE, SEARCH and
  UID SEARCH, FETCH and UID FETCH (headers, body, full message,
  envelope, body structure), APPEND, STORE and UID STORE, COPY/MOVE
  and UID COPY/MOVE, EXPUNGE and UID EXPUNGE, CREATE/DELETE/RENAME,
  SUBSCRIBE/UNSUBSCRIBE, STATUS, CLOSE, IDLE, NOOP, and LOGOUT,
  over implicit TLS, STARTTLS, or plain local connections. Mailbox
  names are modified UTF-7 on the wire. Tested against the local
  mock server in `examples/mock_imap.py` in all three modes.
- Multi-message SMTP sessions: `smtp_connect` / `smtp_send` /
  `smtp_quit` and `send_many` send any number of messages over one
  connection (RSET between transactions); `send` is unchanged.
- OAuth2 authentication for SMTP and IMAP: XOAUTH2 and OAUTHBEARER
  with a caller-supplied access token, plus CRAM-MD5 on both.
- DKIM signing and verification: rsa-sha256 (PEM PKCS#1/PKCS#8,
  1024-4096 bit) and ed25519-sha256, simple/relaxed
  canonicalization, DNS record generation. Configured per SMTP
  config or standalone via `dkim_sign`.
- Inline images (`Content-ID`), RFC 2047 header decoding, and a
  local mock SMTP server (`examples/mock_smtp.py`) for the live
  tests.

- Tested with Blood 0.0.28.

## [0.1.0] - 2026-12-31


### Added

- Text and HTML mail with attachments.
- STARTTLS and implicit TLS transport, with AUTH PLAIN and LOGIN.
- Message building with generated Date and Message-ID headers.

Tested with Blood toolchain 0.0.28.
