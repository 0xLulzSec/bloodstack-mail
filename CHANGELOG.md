# Changelog

All notable changes to this package are documented in this file.
The format follows Keep a Changelog, and versions follow semantic versioning.

## [Unreleased]

### Added

- IMAP client: LOGIN, CAPABILITY, LIST, SELECT/EXAMINE, SEARCH and
  UID SEARCH, FETCH and UID FETCH (headers, body, full message),
  NOOP, and LOGOUT, over implicit TLS, STARTTLS, or plain local
  connections. Tested against the local mock server in
  `examples/mock_imap.py` in all three modes.

## [0.1.0] - 2026-12-31

### Added

- Text and HTML mail with attachments.
- STARTTLS and implicit TLS transport, with AUTH PLAIN and LOGIN.
- Message building with generated Date and Message-ID headers.

Tested with Blood toolchain 0.0.28.
