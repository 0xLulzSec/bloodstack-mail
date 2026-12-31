# Changelog

All notable changes to this package are documented in this file.
The format follows Keep a Changelog, and versions follow semantic versioning.

## [Unreleased]

- Audit fixes: DKIM oversigned/absent headers now hash as the
  empty string (RFC 6376 5.4) instead of a synthetic `name:`
  header, so signatures verify at conforming verifiers; RSA
  verification rejects signature representatives `>= modulus`;
  SMTP DATA no longer adds a blank line before the terminator
  (`smtp_data_payload`); multi-byte UTF-8 no longer panics in
  DKIM relaxed canonicalization, `imap_quote`, quoted-string
  parsing or modified-UTF-7 decode.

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
  One named negative test (`negative diff r4 ...`), 105 tests.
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

## [0.1.0] - 2026-12-31

### Added

- Text and HTML mail with attachments.
- STARTTLS and implicit TLS transport, with AUTH PLAIN and LOGIN.
- Message building with generated Date and Message-ID headers.

Tested with Blood toolchain 0.0.28.
