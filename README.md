# bloodstack-mail

Status: Published (pre-release) — not Shipped, not production-ready (no tag, release, or shipped gate yet); experimental, API may change.

An SMTP and IMAP client with a MIME builder and DKIM signing in
**pure Blood Lang**. Send text and HTML mail with attachments and
inline images over STARTTLS or implicit TLS, many messages per
connection, authenticated with AUTH SCRAM-SHA-256, PLAIN, LOGIN, CRAM-MD5,
or OAuth2 (XOAUTH2 / OAUTHBEARER), with SMTP PIPELINING, a
connection pool, and a persistent file outbox, and DKIM-signed with rsa-sha256
or ed25519-sha256. Read and manage mail back with IMAP: LOGIN or
AUTHENTICATE, LIST, SELECT/EXAMINE, SEARCH, FETCH (headers, body,
full, envelope, body structure), APPEND, STORE, COPY, MOVE,
EXPUNGE, mailbox create/delete/rename, STATUS, and IDLE, over
implicit TLS or STARTTLS. No dependencies beyond Blood's own TLS
packages.

## Install

No release tag exists yet for this package (local development version 0.2.0), so there is no pinned `blood pkg add github:…@vX.Y.Z` install to copy today. Clone the repository next to your project and vendor it as a path dependency in `package.blood`:

```blood
Dep { name: "bloodstack_mail", source: .Path { path: "../bloodstack-mail" }, caps: [.Fs, .Net, .Random], allow_ffi: true }
```

Path dependencies must be workspace members: put a `workspace.blood`
at the common ancestor of your project and the clone, declaring both
(a bare `../bloodstack-mail` path dependency without it is refused by the
toolchain):

```blood
Workspace {
    members: ["app", "bloodstack-mail"]
    toolchain: "0.0.28"
}
```

That is, `app/` (your project; replace `app` with its directory name)
sits next to `bloodstack-mail/` under that ancestor, and the `Dep` above goes in
`app/package.blood`. If your layout differs, adjust the member names
and the `Dep` path together so both still resolve to workspace members.

Your root program provides the runtime layers once:

```blood
provide { std.sys.Host, std.os.Libc, tls.awslc.Sys, tls.awslc.Live } {
    // call bloodstack_mail.send(...) here
}
```

Grant `allow_ffi: true` on the dependency edge, as the TLS backend
links native crypto.

## Quick start

```blood
namespace app

pub fn main() needs { std.sys.Stdio } fails { std.sys.IoError } {
    provide { std.sys.Host, std.os.Libc, tls.awslc.Sys, tls.awslc.Live } {
        let config = bloodstack_mail.Config {
            host: "smtp.example.com",
            port: 587,
            username: "ana@example.com",
            password: "secret",
            helo: "example.com",
            tls: "starttls",
            auth: "auto",
        }
        let msg = bloodstack_mail.Message {
            from: bloodstack_mail.named("Ana", "ana@example.com"),
            to: [bloodstack_mail.named("Budi", "budi@example.com")],
            cc: [],
            bcc: [bloodstack_mail.address("audit@example.com")],
            subject: "Halo dari Blood",
            text: "Halo Budi, ini versi teks.",
            html: "<p>Halo <b>Budi</b>, ini versi HTML.</p>",
            attachments: [
                bloodstack_mail.attachment(
                    "catatan.txt", "text/plain",
                    std.bytes.of_str("isi lampiran\n"),
                ),
            ],
        }
        match bloodstack_mail.send(config, msg) {
            .Ok(reply) => std.sys.Stdio.write_out("sent: ${reply}\n")?,
            .Err(m) => std.sys.Stdio.write_out("error: ${m}\n")?,
        }
    }
}
```

`send` fills in `Date` (range-checked), a random `Message-ID` and a
random MIME boundary from fresh OS entropy when you leave them empty
(fail-closed: no entropy, no send; identical messages get different
IDs and boundaries, so body content cannot predict the delimiter),
and returns the server's final `250` text. `prepare_mime_random`
is that send-path preparation; `prepare_mime`/`build_mime` stay
deterministic for mocks and golden tests, and a caller-set
`boundary`/`message_id` is honoured after validation. The random
boundary candidate is scanned against the whole message (bodies,
subject, addresses, custom headers, attachment
filename/type/Content-ID and attachment base64); a caller boundary
occurring anywhere in the message is refused, so the only boundary
strings in the rendered MIME are delimiters. Nested
`multipart/mixed`/`multipart/alternative` levels use distinct
`-mixed`/`-alt` boundaries.

## Configuration

| Field | Default | Meaning |
|---|---|---|
| `host` | `127.0.0.1` | DNS name, IPv4 or IPv6 literal (bracketed IP-literal form such as `[::1]` also accepted and read as the same host); every resolved address is tried |
| `port` | `587` | submission port |
| `username` / `password` | empty | empty username skips AUTH; password/token without username is a config error |
| `allow_insecure_plain` | `false` | opt-in: credentials over `plain` to a non-loopback host (default: loopback only) |
| `allow_password_fallback` | `false` | opt-in: `auth: auto` with a token may fall back to password auth when no OAuth2 mechanism is offered |
| `helo` | `localhost` | name sent with EHLO/HELO |
| `tls` | `starttls` | `starttls` (required upgrade), `implicit` (TLS from connect, port 465 style), or `plain` (local relays only) |
| `auth` | `auto` | `auto` picks XOAUTH2/OAUTHBEARER when `oauth_token` is set and offered, else SCRAM-SHA-256, PLAIN, LOGIN, then CRAM-MD5; or force `scram-sha-256`, `plain`, `login`, `cram-md5`, `xoauth2`, `oauthbearer`, `none` |
| `oauth_token` | empty | OAuth2 access token for XOAUTH2/OAUTHBEARER; obtaining/refreshing it is the caller's job, `username` is the mailbox address |
| `dkim_domain` / `dkim_selector` / `dkim_private_key` | empty | set all three to DKIM-sign every message (see DKIM below) |
| `dkim_algorithm` | from key | `rsa-sha256` or `ed25519-sha256` (recommended) |
| `dkim_allow_nonconstant_time_rsa` | `false` | must be `true` to sign `rsa-sha256`: RSA signing is not constant-time (timing side channel) |
| `dkim_canonicalization` | `relaxed/relaxed` | or `simple/simple`, or a mix |
| `tls_server_name` | host | SNI **and the authenticated certificate identity** — setting it means trusting that name for `host` |
| `tls_root_pem` | system roots | path to a PEM trust anchor file |
| `connect_timeout_ms` | `10000` | bound on each connect attempt, per resolved address |
| `read_timeout_ms` | `30000` | bound on waiting for the next chunk of a reply, and on the TLS handshake |
| `write_timeout_ms` | `30000` | bound on waiting for a write to make progress |
| `budget_wire_out_bytes` | `268435456` | aggregate session/batch wire-out budget (see MailBudget below); 1..1 GiB, 0 rejected |
| `budget_wire_in_bytes` | `67108864` | aggregate session reply-byte budget |
| `budget_stored_bytes` | `67108864` | aggregate rendered-MIME (held) byte budget |

With `tls: "starttls"` the client refuses to continue when the server
does not offer STARTTLS, and credentials are never sent on a connection
that was supposed to be encrypted but is not. The TLS handshake seed
is 32 fresh bytes from the operating system's random source on every
connection; if that source fails, returns the wrong length, or
returns a degenerate low-entropy pattern, the connection is refused
rather than seeded from anything predictable. EHLO extensions are parsed
and enforced: STARTTLS as above, AUTH mechanisms only as advertised
(including the legacy `AUTH=PLAIN` spelling), the advertised `SIZE`
limit checked against the built message before `MAIL FROM` (which
then declares `SIZE=`), and 8-bit message data refused unless
`8BITMIME` was offered (declared as `BODY=8BITMIME`). A malformed
`SIZE` value (including the defensive `SIZE=<n>` spelling, and
contradictory duplicate `SIZE` lines, and parameterised
`STARTTLS`/`8BITMIME` lines) is an error, never read as unlimited,
and the capability set is validated before STARTTLS and before
AUTH, so malformed caps abort the dialogue before any credential
is sent. Timeout values
must be 1..600000 ms; zero is rejected rather than meaning "wait
forever", and a timed-out connect, read or write surfaces as an
error naming the timeout. The same three timeout fields exist on
`ImapConfig` with the same meaning.

## Messages

`Message` fields: `from`, `to`, `cc`, `bcc`, `reply_to`, `subject`,
`text`, `html`, `attachments`, `headers` (custom `Vec<(str, str)>`),
`date`, `message_id`, `boundary` (set it for deterministic output;
left empty on the send path, the boundary and Message-ID are random).

- Text plus HTML becomes `multipart/alternative`; attachments wrap the
  body in `multipart/mixed` with base64 parts wrapped at 76 columns.
  `inline_image("logo1", "image/png", data)` makes an inline part with
  `Content-ID: <logo1>` for `cid:logo1` references in the HTML.
- Non-ASCII bodies are base64 with `charset=utf-8`; non-ASCII subjects
  and display names use RFC 2047 encoded-words.
- Bcc addresses receive the mail through the envelope and never appear
  in headers. The envelope itself is deduplicated
  (`envelope_recipients`): the same mailbox listed in To and Bcc (or
  twice in To, in any case) gets exactly one `RCPT TO`, first
  occurrence wins, while the headers still render every listed
  address. The mock dialogue and the real send path share this, so
  they cannot drift.
- Every header-bound field is checked before sending: From, To, Cc,
  Bcc and Reply-To (display name and address), subject, date,
  message-id, custom headers, attachment filename, content type and
  Content-ID, and the MIME boundary. CR, LF, NUL and other control
  bytes are rejected with an error, never sanitized silently.
  Custom headers may not override a header the builder owns (From,
  To, Bcc, Subject, Content-Type, DKIM-Signature, and friends),
  attachment content types are a plain `type/subtype` pair, a
  caller-supplied `date` must be a real RFC 5322 date-time (real
  month/day/clock, leap years honoured), `message_id` must be
  `<dot-atom@domain>`, `boundary` must be RFC 2046 bchars, and
  config `host`/`helo`/`tls_server_name` must be an LDH hostname
  (no underscore or wildcard; `xn--` labels must be well-formed
  punycode), a canonical IPv4 address (no inet_aton shorthand
  such as `127.1` or `0177.0.0.1`), or a strict IPv6 literal
  (bare `::1` or bracketed `[::1]`; brackets around a DNS name
  stay invalid, and the loopback/plain-credential gate reads
  both spellings alike).
  SMTP replies are framed by CRLF only -- bare LF/CR, control
  bytes and bidi characters in a reply are protocol errors, an
  enhanced status code whose class contradicts the reply code
  is ignored, and a parameterised `STARTTLS FOO` / `STARTTLS=1`
  never reads as STARTTLS offered. An IMAP literal length past
  the response budget (or overflowing) never parses as "no
  literal", a literal marker on a continuation/tagged line or
  bare CR/LF/control/bidi outside a literal is a `BAD` desync,
  and a tagged `BAD`/unknown status kills the session (`NO`
  leaves it usable).
- Differential hardening: a display name containing an
  encoded-word is encoded whole (never quoted-verbatim for a
  MUA to decode), header values with a token too long to fold
  use encoded-words, and long `Content-Disposition` /
  `DKIM-Signature` headers fold at parameter/tag boundaries --
  no emitted header line exceeds 998 octets. The pure SMTP/IMAP
  command builders strip command-breaking bytes (CRLF, spaces,
  angle brackets, unsafe tags/sequence sets/flags) so they are
  safe to call directly. Buffered unsolicited SMTP reply data
  before a command is a desync error, never consumed as the
  next reply; a stale/garbage IMAP response line is `BAD`.
  Server error text is credential-redacted (`redact_secrets`):
  a server echoing the password, OAuth2 token, or SASL blob
  back in a failure reply does not leak it into caller logs.
  Bearer tokens containing a space and trivial CRAM-MD5
  challenges (< 8 bytes) are refused. SEARCH criteria carrying
  an unquoted IMAP literal marker (`{n}`/`{n+}`) are refused
  before they can desync the session, flag atoms may not carry
  `{`/`]`, Unicode line/bidi separators (U+2028/U+2029/U+061C
  and kin) are rejected in header fields like CR/LF, custom
  headers may not forge delivery/trace headers (Delivered-To,
  X-Original-To, Envelope-To, ...), duplicate Content-IDs are
  refused, credential redaction also covers unpadded/base64url/
  percent-encoded echoes, and `LOCALHOST` resolves as loopback
  exactly as the plain-credential check reads it.

Build the wire format without sending:

```blood
let mime = bloodstack_mail.build_mime(msg)   // Result<str, str>
```

## Send outcomes and aggregate budget

`send_outcome(config, msg)`, `smtp_send_outcome(session, msg)` and
`send_many_outcomes(config, msgs)` return a typed `SendOutcome`
instead of a bare string: `kind` is `accepted`, `rejected`,
`not_sent` or `ambiguous`, with `stage`, `code`, `reply`,
`message_id`, `retryable`, `accepted_rcpts`, `rejected_rcpts` and
`cause`. The Message-ID is generated before DATA (when you left it
empty) and returned in every variant. Failure before the DATA
terminator starts is `not_sent` (safe to retry, reuse the same
Message-ID); failure writing the terminator or reading the final
reply (EOF, timeout, a partial `25` then close, garbage) is
`ambiguous` -- the server may have accepted the message, so never
retry blindly: reconcile by Message-ID first. A complete final
reply is `accepted` (250) or `rejected` (4xx `retryable`, 5xx
permanent; 552 is rejected, never ambiguous). There is no internal
retry, ever; after `ambiguous` the session is dead
(`session.alive == false`) and later batch messages are
`not_sent` at stage `connect` with their own Message-IDs, in
order. One refused recipient fails the whole message (no partial
send); the outcome lists who was accepted before the refusal.
Legacy `send`/`smtp_send`/`send_many` remain as lossy wrappers:
an ambiguous outcome becomes an `ambiguous: ... message_id=...`
error naming the ID. `retryable` is false for validation/config
`not_sent` outcomes (retrying the identical message can never
succeed) and true for transport/budget ones. The outcome
invariant is enforced, not just documented: the constructors
reclassify a reply that contradicts the requested kind (a 552
handed to the accepted constructor is `rejected`, a 250 handed
to the rejected constructor is `accepted`, any other code is
`ambiguous`), `classify_data_outcome` with no terminator started
is always `not_sent` whatever stray code it is given, and a
struct-literal outcome whose kind contradicts its code (or
whose kind is unknown) is a protocol error in the legacy
wrapper, never read at face value -- a refused message cannot
read as sent. Stage, message-id and cause text are sanitized
in wrapper errors so they cannot inject a second log line, and
a `not_sent` cause without a category prefix is wrapped as
`transport:` so every returned error stays classifiable.

Per-item caps (25 MiB message, 1000 recipients, ...) are joined by
an aggregate `MailBudget`: one session/batch charges `wire_out`,
`wire_in` (reply bytes) and `stored` (rendered MIME held) against
finite limits (`budget_*_bytes` above; 0 never means unlimited,
ceiling 1 GiB). Charges are checked before bytes are sent or
held, overflow-safely; exceeding the budget before DATA is a
`not_sent` outcome at stage `budget` with a
`budget: LimitExceeded(stage=..., counter=..., limit=..., used=..., amount=...)`
cause and zero DATA bytes sent -- so `send_many` cannot send 1000
near-cap messages over one session. `mail_budget_check_batch`
preflights a batch's estimated aggregate before connecting.
IMAP sessions carry the same aggregate for response bytes
(`budget_wire_in_bytes`/`budget_stored_bytes` on `ImapConfig`),
a literal declared over budget is refused from its header line
before the payload is waited for, and one IMAP response must
complete within `response_deadline_ms` (default 600000) however
slowly it trickles.

## Many messages, one connection

`send` opens a fresh connection per message. For batches, open a
session once — one EHLO, one TLS handshake, one AUTH — and thread
the linear session value through `smtp_send`; RSET separates
transactions, and a rejected message leaves the session usable for
the next one:

```blood
let session = match bloodstack_mail.smtp_connect(config) {
    .Ok(v) => v,
    .Err(m) => return std.sys.Stdio.write_out("connect: ${m}\n"),
}
let (s1, r1) = bloodstack_mail.smtp_send(move session, first)
let (s2, r2) = bloodstack_mail.smtp_send(move s1, second)
let bye = bloodstack_mail.smtp_quit(move s2)
```

Or hand the whole batch over: `send_many(config, msgs)` returns one
`Result` per message, in order, over a single connection.
`smtp_noop`, `smtp_rset`, and `smtp_close` (close without QUIT)
round out the session operations; `session.capabilities`,
`session.secure`, and `session.alive` are readable between sends.
When the server advertises `PIPELINING`, `MAIL FROM` and every
`RCPT TO` are sent as one RFC 2920 group and the replies are
consumed in order (all of them, even on failure, before RSET
recovery); `DATA` is still sent only after every envelope
reply is good, so one refused recipient fails the whole
message with no partial send, exactly as without pipelining.

For repeated batches, `smtp_pool_new(max_idle)` /
`smtp_pool_checkout(pool, config)` / `smtp_pool_checkin(pool,
session)` / `smtp_pool_close(pool)` pool idle authenticated
sessions for one config identity (the pool key fingerprints
the password/token and DKIM key, so a session authenticated
under different credentials is never reused for a new
config). Checkout NOOP-health-checks pooled sessions, drops
dead ones, resets the aggregate budget, and connects fresh
when the pool is empty; checkin closes dead, foreign, or
excess sessions instead of pooling them.

## Persistent outbox

`outbox_enqueue(dir, config, msg)` renders and DKIM-signs the
message once and durably queues it as one SHA-256-checked
file in a caller-owned directory (write-atomic, under a
directory lock; the same Message-ID can never double-queue).
`outbox_drain(dir, config, max)` claims entries by atomic
rename and sends the stored MIME verbatim -- same Message-ID,
same signature -- over one session: accepted deletes the
entry, a retryable outcome requeues it with `attempts + 1`,
a permanent failure parks it as `.dead`, and an ambiguous
DATA outcome parks it as `.ambiguous`, never auto-retried
(reconcile by Message-ID). `outbox_recover(dir)` at startup
moves stale `.sending` claims from a crashed drain to
`.ambiguous` for the same reason. `outbox_list(dir, state)` /
`outbox_read(dir, id, state)` inspect the queue. No
credentials are stored (config is supplied at drain time);
the directory holds message bodies at rest, so keep it
private -- the package does not encrypt it.

## DKIM signing

Set `dkim_domain`, `dkim_selector`, and `dkim_private_key` in the
SMTP config and every message is signed before DATA. The key is an
RSA private key in PEM form (PKCS#1 or PKCS#8, 1024–4096 bit) for
`rsa-sha256`, or a base64 32-byte Ed25519 seed (or PKCS#8 PEM) for
`ed25519-sha256` (RFC 8463). Canonicalization defaults to
`relaxed/relaxed`; the signed header set defaults to From, To, Cc,
Reply-To, Subject, Date, Message-ID, MIME-Version and Content-Type
-- named in `h=` whether present or not, so a Cc/Reply-To added in
transit to a message that had none also breaks the signature --
with every signed singleton oversigned so a second instance added
in transit breaks it too.

The same machinery is available standalone:

```blood
let dkim = bloodstack_mail.DkimConfig {
    domain: "example.com",
    selector: "mail1",
    private_key: pem_text,          // or base64 Ed25519 seed
    timestamp: 1700000000,          // 0 omits t=
}
let signed = bloodstack_mail.dkim_sign(mime, dkim)        // Result<str, str>
let record = bloodstack_mail.dkim_dns_record(dkim)        // "v=DKIM1; k=rsa; p=..."
let ok = bloodstack_mail.dkim_verify(signed_text, public_key_p)
```

Publish `record` as the TXT value at
`<selector>._domainkey.<domain>`. `dkim_verify` checks the first
DKIM-Signature against a `p=` public key (base64 SPKI for RSA,
base64 raw key for Ed25519); DNS lookup and DMARC alignment are
the caller's job. The RSA private operation is a pure-Blood
Montgomery modexp — correct, but not constant-time, so RSA
signing is refused unless `allow_nonconstant_time_rsa: true`
(`dkim_allow_nonconstant_time_rsa` in the SMTP config)
acknowledges the timing side channel; ed25519-sha256 is the
recommended default and is not gated, and neither is RSA
verification (public key). For
`dkim_verify` is strict about message shape: bare CR/LF,
malformed header lines, a leading continuation, whitespace
before a header colon, and multiple `From` headers are
refused rather than normalized or silently dropped, a future
`t=` (over a day ahead) is not valid, `i=` must have exactly
one `@` inside `d=`, and `aligned_from` parses the From
addr-spec (a quoted display name cannot fake alignment). A
`b=` tag folded onto its own line verifies like the one-line
form. For receiver compatibility, dual-signing (one RSA selector, one
Ed25519 selector) is the usual deployment — with the RSA
not-constant-time timing risk above, acknowledged explicitly;
call `dkim_sign` twice or send with one algorithm configured.

## Reading mail (IMAP)

`imap_connect_login` connects, negotiates TLS, and logs in. A session
is a linear value: every operation takes it by `move` and hands it
back with the result, so thread it through `s1`, `s2`, and so on.
`imap_logout` consumes it.

```blood
let config = bloodstack_mail.ImapConfig {
    host: "imap.example.com",
    port: 993,
    username: "ana@example.com",
    password: "secret",
    tls: "implicit",
}
let session = match bloodstack_mail.imap_connect_login(config) {
    .Ok(v) => v,
    .Err(m) => return std.sys.Stdio.write_out("connect: ${m}\n"),
}
let (s1, boxes) = bloodstack_mail.imap_list(move session, "", "*")
let (s2, info) = bloodstack_mail.imap_select(move s1, "INBOX")
let (s3, unseen) = bloodstack_mail.imap_search(move s2, "UNSEEN")
let (s4, heads) = bloodstack_mail.imap_fetch(move s3, "1", "headers")
let (s5, bodies) = bloodstack_mail.imap_uid_fetch(move s4, "102", "body")
let bye = bloodstack_mail.imap_logout(move s5)
```

Each result is a `Result`: `imap_list` yields `Vec<Mailbox>`
(`name`, `delimiter`, `flags`), `imap_select` and `imap_examine`
(read-only) yield `SelectInfo` (`exists`, `recent`, `unseen`,
`uid_validity`, `uid_next`, `flags`, `read_only`), `imap_search`
and `imap_uid_search` yield `Vec<u64>` of sequence numbers or UIDs,
and `imap_fetch` / `imap_uid_fetch` yield `Vec<ImapMessage>`
(`seq`, `uid`, `flags`, plus the fetched text).

FETCH targets are `"headers"` (header block in `.headers`), `"body"`
(text part in `.body`), `"full"` (whole RFC 5322 message in `.raw`),
`"envelope"` (parsed `Envelope` in `.envelope`: date, subject,
from/sender/reply-to/to/cc/bcc, in-reply-to, message-id, with
RFC 2047 encoded-words decoded), and `"structure"` (raw
BODYSTRUCTURE in `.structure`, flattened leaf parts in `.parts`:
type, subtype, encoding, size, filename, disposition), over a
sequence set such as `"1"`, `"1:5"`, or `"2,4,9"`. In a parsed
ENVELOPE, group start/end markers (mailbox = group name, host
`NIL`) and any other hostless entry are not mailboxes and never
surface as invented recipients; only entries whose mailbox/host
pair forms one valid addr-spec are rendered. The pure
`imap_parse_envelope` is lossy (absent/malformed input reads as
an empty or partial `Envelope`); `imap_parse_envelope_checked`
is the fail-closed variant, reporting a missing ENVELOPE item,
a field count other than ten, an unterminated quote, unbalanced
parentheses or a misshapen address entry as a `protocol:` error
(excess nesting/size as `budget:`). FETCH always asks
for UID, FLAGS and RFC822.SIZE (`.size`) and uses `BODY.PEEK`, so
reading mail does not set the `\Seen` flag. Pull one header out of a
header block with `imap_header_value(headers, "Subject")`, or
`imap_header_value_decoded` for the RFC 2047-decoded value;
continuation lines are unfolded and the name match ignores case.
`decode_header` is also available standalone (UTF-8 and ISO-8859-1
encoded-words, B and Q).

SEARCH criteria are passed through as written, for example `"ALL"`,
`"UNSEEN"`, `"FROM \"ana@example.com\""`, or
`"SINCE 1-Jan-2026 SUBJECT \"halo\""`. CR/LF in criteria, mailbox
names, and credentials is rejected before anything is sent.

IMAP configuration (`ImapConfig`): `host`, `port` (default 993),
`username`, `password`, `tls` (`"implicit"` by default, `"starttls"`
for a required upgrade after the greeting, or `"plain"` for local
servers), `tls_server_name`, `tls_root_pem`, and the three
`*_timeout_ms` fields, with the same meaning as the SMTP fields
above. With `tls: "starttls"` the client
refuses to continue when STARTTLS is not advertised, capabilities
are re-read after the upgrade, and LOGIN is refused on an
unencrypted connection when the server advertises `LOGINDISABLED`.
`imap_connect` plus `imap_login` are available when you want the
steps separately; `imap_capability`, `imap_noop`, and `imap_close`
(close without LOGOUT) round out the session operations. Session
fields `capabilities`, `greeting`, `selected`, `secure`, and
`authenticated` are readable between operations.

Authentication: `ImapConfig.auth` is `"login"` by default, or
`"xoauth2"` / `"oauthbearer"` (with `oauth_token`), `"cram-md5"`,
or `"auto"` (XOAUTH2/OAUTHBEARER when a token is set and offered, else SCRAM-SHA-256 when offered, else LOGIN). The
steps are also available separately as
`imap_authenticate_xoauth2`, `imap_authenticate_oauthbearer`, and
`imap_authenticate_cram_md5`. As with SMTP, obtaining and refreshing
the OAuth2 token is the caller's job.

Managing mail, on the same session:

```blood
let (s1, _) = bloodstack_mail.imap_append(move s0, "INBOX", ["\\Seen"], "", mime_text)
let (s2, updated) = bloodstack_mail.imap_store(move s1, "3", "+FLAGS", ["\\Flagged"], false)
let (s3, _) = bloodstack_mail.imap_uid_copy(move s2, "103", "Archive")
let (s4, _) = bloodstack_mail.imap_uid_move(move s3, "104", "Archive")
let (s5, _) = bloodstack_mail.imap_expunge(move s4)          // or imap_uid_expunge
let (s6, status) = bloodstack_mail.imap_status(move s5, "INBOX")
let (s7, updates) = bloodstack_mail.imap_idle(move s6, 60)   // untagged lines, then DONE
```

`imap_store` / `imap_uid_store` take `"+FLAGS"`, `"-FLAGS"` or
`"FLAGS"` and a `silent` flag, returning the updated flag sets
unless silent. `imap_move` / `imap_uid_move` (RFC 6851) are refused
locally when the server did not advertise MOVE. Mailbox management:
`imap_create`, `imap_delete`, `imap_rename`, `imap_subscribe`,
`imap_unsubscribe`, and `imap_close_mailbox` (CLOSE, staying logged
in). Mailbox names are Unicode in the API and modified UTF-7
(RFC 3501) on the wire — `"Entwürfe"` is sent as `Entw&APw-rfe` and
LIST results are decoded back; `imap_mutf7_encode` /
`imap_mutf7_decode` are exposed for custom transports.

## Addresses

```blood
bloodstack_mail.is_valid_address("ana.putri+tag@mail.example.co.id")  // true
bloodstack_mail.parse_address("Ana Putri <ana@example.com>")          // Result<Address, str>
bloodstack_mail.format_address(bloodstack_mail.named("Ana", "ana@example.com"))
```

Validation covers local-part characters and length, dot rules, domain
labels, and a letters-only or well-formed punycode (`xn--p1ai`) final
label; a raw non-ASCII (homograph) domain is refused. `parse_address`
parses exactly one mailbox: a second addr-spec, group, comment or
route in the display-name position is refused, and a quoted name must
be one well-formed quoted-string. Quoted local parts and address
literals are not accepted.

## Protocol helpers

The dialogue is also available as pure functions, handy for tests and
custom transports: `parse_reply`, `capabilities`, `has_capability`,
`auth_mechanisms`, `smtp_capabilities` / `parse_capabilities`
(parsed STARTTLS, AUTH, SIZE and 8BITMIME), `check_smtp_limits`,
`mail_from_cmd_for`, `validate_message`, `validate_config` /
`validate_imap_config`, `choose_auth` / `choose_auth_token`, the `*_cmd`
builders, `dot_stuff`, `base64_wrapped`, `base64_decode`,
`encode_header` / `decode_header`, `format_date`, `xoauth2_response`,
`oauthbearer_response`, `cram_md5_response`,
`scram_client_first` / `scram_client_final` /
`scram_verify_server_final`, `hmac_sha256`,
`pbkdf2_hmac_sha256`, `md5_bytes`,
`hmac_md5`, `rsa_sign_sha256` / `rsa_verify_sha256`, and `run_mock` /
`run_mock_many`, which run the full EHLO → STARTTLS → AUTH →
(MAIL → RCPT → DATA → RSET)* → QUIT sequence against scripted server
replies and return every line sent. The IMAP side has the same
shape: `imap_quote`, the `imap_*_cmd` builders, `imap_extract`
(literal-aware response framing), `imap_parse_capabilities`,
`imap_parse_list`, `imap_parse_select`, `imap_parse_search`,
`imap_parse_fetch`, `imap_parse_envelope`, `imap_parse_structure`
(plus the checked variants `imap_parse_envelope_checked` and
`imap_parse_structure_checked`, which report malformed ENVELOPE /
BODYSTRUCTURE input as a `protocol:` error instead of an empty
or partial result), `imap_parse_status`, `imap_header_value`, and the
modified UTF-7 pair.

## Limits

- SMTP PIPELINING covers the MAIL/RCPT envelope group only
  (DATA and its body are never pipelined, by design, so the
  no-partial-send outcome semantics hold); the connection
  pool is per-process and per config identity, with no
  background reaping -- idle sessions are health-checked at
  checkout, and a server-side idle timeout surfaces there.
  IMAP operations on a session run one at a time.
- OAuth2 tokens are used, not obtained: no authorization flow,
  token refresh, or provider discovery. SASL mechanisms are
  PLAIN, LOGIN, CRAM-MD5, SCRAM-SHA-256 (SMTP and IMAP, gs2
  `n,,` -- no channel binding, so not SCRAM-SHA-256-PLUS;
  username/password are UTF-8 as-is, no SASLprep
  normalization; server iteration counts outside
  4096..600000 are refused, and a server-final verifier is
  required), XOAUTH2 and OAUTHBEARER. No DIGEST-MD5 or
  EXTERNAL.
- DKIM covers rsa-sha256 and ed25519-sha256 with simple/relaxed
  canonicalization (FWS around the `c=`/`q=` slash, as in
  `c=relaxed / simple`, is accepted per the RFC 6376 grammar;
  the pure `dkim_canonicalize_*` helpers take the closed
  `DkimCanonMode` enum -- parse caller text with
  `dkim_canon_mode`, where an unknown mode name is a
  `validation:` error, never guessed as `simple` or
  `relaxed`); no rsa-sha1 (deprecated by RFC 8301), no `l=`
  body-length tag, no `z=` copied headers, and verification checks
  one signature against a caller-supplied key — no DNS lookup or
  DMARC evaluation. The RSA private operation is not constant-time;
  RSA signing requires the explicit acknowledgement above.
  No S/MIME or PGP.
- IMAP covers LOGIN, AUTHENTICATE (XOAUTH2/OAUTHBEARER/CRAM-MD5/SCRAM-SHA-256),
  CAPABILITY, LIST, SELECT/EXAMINE, SEARCH and UID SEARCH, FETCH
  and UID FETCH (headers, body, full, envelope, structure),
  APPEND, STORE and UID STORE, COPY/MOVE and UID COPY/MOVE,
  EXPUNGE and UID EXPUNGE, CREATE/DELETE/RENAME,
  SUBSCRIBE/UNSUBSCRIBE, STATUS, CLOSE, IDLE, NOOP, and LOGOUT.
  There is no CONDSTORE/QRESYNC, SORT/THREAD, quota, ACL, or
  partial FETCH (`BODY[]<offset.count>`); `imap_idle` waits for a
  caller-chosen number of seconds (wall-clock deadline) and returns
  the untagged updates it collected (capped at 10000 updates /
  1 MiB, charged to the session budget), so long-lived watching is
  a loop of IDLE calls. A `* BYE` or a closed connection mid-IDLE
  is terminal: it returns promptly with the session dead.
- Message text is handled as UTF-8 strings, and one IMAP response
  is capped at 64 MiB; binary or very large messages are out of
  scope for FETCH.
- TLS certificate verification uses system roots or `tls_root_pem`;
  there is no option to skip verification.
- Plain mode exists for local relays; credentials over plain are
  loopback-only unless `allow_insecure_plain` is set explicitly
  (SMTP and IMAP, including AUTHENTICATE and LOGINDISABLED), and a
  configured OAuth2 token never silently downgrades to password
  auth when the server hides XOAUTH2/OAUTHBEARER
  (`allow_password_fallback` opts in). A PREAUTH greeting is
  refused at connect unless `allow_preauth` is set, and mailbox
  commands require an authenticated session with a known user
  (or that explicit PREAUTH opt-in), so PREAUTH can never skip
  login as an unknown identity.
- Errors carry a category prefix (`config:`, `protocol:`,
  `auth:`, `tls:`, `budget:`, `validation:`, `transport:`,
  `ambiguous:`);
  `mail_error_category` extracts it (every error this package
  returns carries one), `classify_smtp_code` /
  `classify_imap_failure` /
  `classify_smtp_failure` classify retryability (a failure after
  the DATA terminator is `unknown`), and `stable_message_id`
  derives a retry-stable Message-ID from an idempotency key.
  The persistent outbox is one file per message in a
  caller-owned directory: no encryption at rest, no
  cross-host coordination, no scheduled retry/backoff (the
  caller decides when to drain), and `.dead` / `.ambiguous`
  entries need caller reconciliation.
- DKIM `dkim_verify` checks one signature; use
  `dkim_verify_detailed` for domain/selector/identity, strict
  From alignment (`aligned_from`: From domain equals `d=`
  exactly; no public-suffix list, so relaxed alignment is the
  caller's PSL check) and expiry. The relaxed helper
  (`dmarc_dkim_aligned` with `strict=false`) is fail-closed
  without a public-suffix list: only a direct subdomain
  relationship aligns, never sibling domains under a shared
  tail (`other.co.uk` vs `example.co.uk`, `evil.co.uk` vs
  `d=co.uk`); sign at the organizational domain or evaluate
  DMARC with a real PSL in the caller. Duplicate tags and `l=` are refused,
  all signed singleton headers are oversigned, RSA signing needs
  >= 2048 bits. No SPF/DMARC evaluation or DNS lookup.
- SMTP AUTH runs only when the server advertised the mechanism in
  its EHLO reply, so a HELO-only server cannot be authenticated to.
  Read/write timeouts bound waiting without progress on a
  wall-clock deadline, and replies also have a total deadline
  that caps each chunk wait at the remaining budget, so a
  trickling peer cannot hold a reply open past it. DNS
  resolution itself has no timeout knob in Blood's stdlib, so a
  hung resolver is bounded only by the OS resolver.

## Development

```bash
blood check
blood test    # 149 tests declared in source (146 in tests.blood +
              # 3 in fuzz_tests.blood), including deterministic
              # SMTP/IMAP parser fuzz; 10 are env-gated live tests
              # (vacuous without env), see tests.blood
cd examples && blood run     # example: MIME output plus mock SMTP/IMAP dialogues
```

The live tests run against the local mock servers in `examples/`
(plain, implicit TLS, and STARTTLS modes; AUTH PLAIN/LOGIN/
CRAM-MD5/SCRAM-SHA-256/XOAUTH2/OAUTHBEARER on both, PIPELINING advertised by the SMTP mock):

```bash
python3 examples/mock_imap.py --port 10143 --mode plain &
IMAP_TEST_HOST=127.0.0.1 IMAP_TEST_PORT=10143 IMAP_TEST_TLS=plain \
    blood test -k "imap live"

python3 examples/mock_smtp.py --port 10025 --mode plain --out /tmp/smtp.json &
MAIL_TEST_HOST=127.0.0.1 MAIL_TEST_PORT=10025 MAIL_TEST_MANY=1 \
MAIL_TEST_USER=ana@example.com MAIL_TEST_TOKEN=test-token \
    blood test -k "live send many"
# /tmp/smtp.json then records the auth mechanism, every command,
# and each DATA payload from the single connection.
```

TLS modes take `--cert`/`--key` on the mocks and `IMAP_TEST_ROOT` /
`MAIL_TEST_ROOT` (the CA PEM) plus `*_TEST_NAME` on the tests. The
mocks are test fixtures, not part of the package.

### Interop checks

`python3 examples/interop_check.py` (Python standard library only,
loopback only) cross-checks both directions:

| Area | Fixture | Direction |
| --- | --- | --- |
| MIME build | Exact `build_mime` bytes for the example message | Blood builds, Python `email` parses text/html/attachment |
| MIME headers | RFC 2047 subject, address, attachment base64 from Python `email` | Python builds, Blood decodes |
| SMTP | Local stdlib SMTP server on loopback, plain mode | Python `smtplib` sends one message, Blood's live-send test sends another; both payloads parse with `email` |
| IMAP | Local mock IMAP server in `examples/` | Python `imaplib` logs in, selects, searches, fetches; Blood's live IMAP test runs against a fresh instance |

Limits: loopback plain-text fixtures and the local mocks only. TLS
modes, real providers, and deliverability are not exercised by the
interop harness; the env-gated live tests above cover TLS against
the mocks. Test against your provider before relying on this in
production.

Requires Blood 0.0.28+. Blood is pre-alpha; APIs may change with the
language.

## License

MIT for this package's own code. SPDX-License-Identifier: MIT. See LICENSE and NOTICE: NOTICE carries third-party attribution for the declared tls / tls.io / tls.awslc dependencies (allow_ffi: true); "MIT" above does not by itself describe those dependencies' licenses.
