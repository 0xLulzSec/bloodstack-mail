# Changelog

All notable changes to this package are documented in this file.
The format follows Keep a Changelog, and versions follow semantic versioning.

## [Unreleased]

- Library shape for registry listing: removed `entry` from the
  library manifest, declared the smallest true `caps` set (`[.Fs, .Net, .Random]`, covering
  the `tls` dependency grants),
  moved the example program to the `examples/` workspace member, and pinned
  the toolchain in `workspace.blood`.

### Added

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
