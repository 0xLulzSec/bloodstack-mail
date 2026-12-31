# Example

`blood run` from the package root builds a text + HTML message with an
attachment, prints the MIME, then runs the SMTP dialogue (EHLO,
STARTTLS, AUTH PLAIN, MAIL FROM, RCPT TO, DATA, QUIT) against a
scripted mock server and prints every line sent.

To deliver real mail, swap `run_mock` for `send` with your server in
`Config`, inside a root `provide` block:

```blood
provide { std.sys.Host, std.os.Libc, tls.awslc.Sys, tls.awslc.Live } {
    let result = bloodstack_mail.send(config, msg)
}
```

For IMAP, `mock_imap.py` in this directory is a local mock server
(plain, implicit TLS, and STARTTLS modes) that the env-gated live
test in `tests.blood` runs against; see the Development section of
the package README for the commands. To read real mail, call
`bloodstack_mail.imap_connect_login` with an `ImapConfig` inside the
same `provide` block, then thread the session through
`imap_list`, `imap_select`, `imap_search`, and `imap_fetch`.

See the package README for the full configuration tables.
