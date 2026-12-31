# bloodstack-mail

An SMTP client and MIME builder in **pure Blood Lang**. Send text and
HTML mail with attachments over STARTTLS or implicit TLS, with AUTH
PLAIN or LOGIN. No dependencies beyond Blood's own TLS packages.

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

## Limits

- One message per connection; no connection pooling or pipelining.
- AUTH PLAIN and LOGIN only; no OAuth2/XOAUTH2 or CRAM-MD5.
- No DKIM signing, S/MIME, or inline images (`Content-ID`) yet.
- TLS certificate verification uses system roots or `tls_root_pem`;
  there is no option to skip verification.
- Plain mode exists for local relays; use STARTTLS or implicit TLS
  anywhere else.

## Development

```bash
blood check
blood test    # 22 tests; the live-send test is env-gated, see tests.blood
blood run     # example: MIME output plus a mock SMTP dialogue
```

Requires Blood 0.0.28+. Blood is pre-alpha; APIs may change with the
language.

## License

MIT.
