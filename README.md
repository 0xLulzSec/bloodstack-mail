# bloodstack-mail

An SMTP and IMAP client with a MIME builder in **pure Blood Lang**.
Send text and HTML mail with attachments over STARTTLS or implicit
TLS, with AUTH PLAIN or LOGIN; read mail back with IMAP LOGIN, LIST,
SELECT, SEARCH and FETCH over implicit TLS or STARTTLS. No
dependencies beyond Blood's own TLS packages.

## Install

```bash
blood pkg add github:0xLulzSec/bloodstack-mail@v0.1.0 --name bloodstack_mail
```

Or vendor the package and add it as a path dependency in `package.blood`.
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

`send` fills in `Date` and `Message-ID` when you leave them empty and
returns the server's final `250` text.

## Configuration

| Field | Default | Meaning |
|---|---|---|
| `host` | `127.0.0.1` | DNS name, IPv4 or IPv6 literal; every resolved address is tried |
| `port` | `587` | submission port |
| `username` / `password` | empty | empty username skips AUTH |
| `helo` | `localhost` | name sent with EHLO/HELO |
| `tls` | `starttls` | `starttls` (required upgrade), `implicit` (TLS from connect, port 465 style), or `plain` (local relays only) |
| `auth` | `auto` | `auto` picks PLAIN when offered, else LOGIN; or force `plain`, `login`, `none` |
| `tls_server_name` | host | SNI and certificate name override |
| `tls_root_pem` | system roots | path to a PEM trust anchor file |

With `tls: "starttls"` the client refuses to continue when the server
does not offer STARTTLS, and credentials are never sent on a connection
that was supposed to be encrypted but is not.

## Messages

`Message` fields: `from`, `to`, `cc`, `bcc`, `reply_to`, `subject`,
`text`, `html`, `attachments`, `headers` (custom `Vec<(str, str)>`),
`date`, `message_id`, `boundary` (set it for deterministic output).

- Text plus HTML becomes `multipart/alternative`; attachments wrap the
  body in `multipart/mixed` with base64 parts wrapped at 76 columns.
- Non-ASCII bodies are base64 with `charset=utf-8`; non-ASCII subjects
  and display names use RFC 2047 encoded-words.
- Bcc addresses receive the mail through the envelope and never appear
  in headers.
- Addresses, subjects and header values are checked before sending;
  newline injection is rejected with an error, never sanitized silently.

Build the wire format without sending:

```blood
let mime = bloodstack_mail.build_mime(msg)   // Result<str, str>
```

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
(text part in `.body`), and `"full"` (whole RFC 5322 message in
`.raw`), over a sequence set such as `"1"`, `"1:5"`, or `"2,4,9"`.
FETCH always asks for UID and FLAGS and uses `BODY.PEEK`, so reading
mail does not set the `\Seen` flag. Pull one header out of a header
block with `imap_header_value(headers, "Subject")`; continuation
lines are unfolded and the name match ignores case.

SEARCH criteria are passed through as written, for example `"ALL"`,
`"UNSEEN"`, `"FROM \"ana@example.com\""`, or
`"SINCE 1-Jan-2026 SUBJECT \"halo\""`. CR/LF in criteria, mailbox
names, and credentials is rejected before anything is sent.

IMAP configuration (`ImapConfig`): `host`, `port` (default 993),
`username`, `password`, `tls` (`"implicit"` by default, `"starttls"`
for a required upgrade after the greeting, or `"plain"` for local
servers), `tls_server_name`, and `tls_root_pem`, with the same
meaning as the SMTP fields above. With `tls: "starttls"` the client
refuses to continue when STARTTLS is not advertised, capabilities
are re-read after the upgrade, and LOGIN is refused on an
unencrypted connection when the server advertises `LOGINDISABLED`.
`imap_connect` plus `imap_login` are available when you want the
steps separately; `imap_capability`, `imap_noop`, and `imap_close`
(close without LOGOUT) round out the session operations. Session
fields `capabilities`, `greeting`, `selected`, `secure`, and
`authenticated` are readable between operations.

## Addresses

```blood
bloodstack_mail.is_valid_address("ana.putri+tag@mail.example.co.id")  // true
bloodstack_mail.parse_address("Ana Putri <ana@example.com>")          // Result<Address, str>
bloodstack_mail.format_address(bloodstack_mail.named("Ana", "ana@example.com"))
```

Validation covers local-part characters and length, dot rules, domain
labels, and a letters-only final label. Quoted local parts and address
literals are not accepted.

## Protocol helpers

The dialogue is also available as pure functions, handy for tests and
custom transports: `parse_reply`, `capabilities`, `has_capability`,
`auth_mechanisms`, `choose_auth`, the `*_cmd` builders, `dot_stuff`,
`base64_wrapped`, `encode_header`, `format_date`, and `run_mock`, which
runs the full EHLO → STARTTLS → AUTH → MAIL → RCPT → DATA → QUIT
sequence against scripted server replies and returns every line sent.
The IMAP side has the same shape: `imap_quote`, the `imap_*_cmd`
builders, `imap_extract` (literal-aware response framing),
`imap_parse_capabilities`, `imap_parse_list`, `imap_parse_select`,
`imap_parse_search`, `imap_parse_fetch`, and `imap_header_value`.

## Limits

- One message per SMTP connection; no connection pooling or
  pipelining. IMAP operations on a session run one at a time.
- SMTP AUTH PLAIN and LOGIN only, and IMAP LOGIN only; no
  OAuth2/XOAUTH2 or CRAM-MD5.
- IMAP covers LOGIN, CAPABILITY, LIST, SELECT/EXAMINE, SEARCH and
  UID SEARCH, FETCH and UID FETCH (headers, body, full), NOOP, and
  LOGOUT. There is no IDLE, APPEND, STORE, COPY, MOVE, or EXPUNGE,
  and no BODYSTRUCTURE or ENVELOPE parsing; headers come back as
  text, with RFC 2047 encoded-words left undecoded.
- Mailbox names are sent as quoted UTF-8, not modified UTF-7, so a
  server that only accepts the encoded form for non-ASCII names
  will reject those names.
- Message text is handled as UTF-8 strings, and one IMAP response
  is capped at 64 MiB; binary or very large messages are out of
  scope for FETCH.
- No DKIM signing, S/MIME, or inline images (`Content-ID`) yet.
- TLS certificate verification uses system roots or `tls_root_pem`;
  there is no option to skip verification.
- Plain mode exists for local relays; use STARTTLS or implicit TLS
  anywhere else.

## Development

```bash
blood check
blood test    # 29 tests; the live tests are env-gated, see tests.blood
blood run     # example: MIME output plus a mock SMTP dialogue
```

The IMAP live test runs against the local mock server in
`examples/mock_imap.py` (plain, implicit TLS, and STARTTLS modes):

```bash
python3 examples/mock_imap.py --port 10143 --mode plain &
IMAP_TEST_HOST=127.0.0.1 IMAP_TEST_PORT=10143 IMAP_TEST_TLS=plain \
    blood test -k "imap live"
```

TLS modes take `--cert`/`--key` on the mock and `IMAP_TEST_ROOT`
(the CA PEM) plus `IMAP_TEST_NAME` on the test. The mock is a test
fixture, not part of the package.

Requires Blood 0.0.28+. Blood is pre-alpha; APIs may change with the
language.

## License

MIT.
