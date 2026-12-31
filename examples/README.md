# Examples

`blood run` from the package root builds a text + HTML message with an
attachment, prints the MIME, then runs a two-message SMTP dialogue
(EHLO, STARTTLS, AUTH XOAUTH2, MAIL FROM, RCPT TO, DATA, RSET, second
message, QUIT — DKIM-signed) against a scripted mock server and
prints every line sent, then parses a scripted IMAP FETCH response.

To deliver real mail, swap `run_mock_many` for `send_many` (or
`smtp_connect` + `smtp_send` per message) with your server in
`Config`, inside a root `provide` block:

```blood
provide { std.sys.Host, std.os.Libc, tls.awslc.Sys, tls.awslc.Live } {
    let results = bloodstack_mail.send_many(config, msgs)
}
```

`mock_smtp.py` and `mock_imap.py` in this directory are local mock
servers (plain, implicit TLS, and STARTTLS modes; AUTH PLAIN, LOGIN,
CRAM-MD5, XOAUTH2 and OAUTHBEARER) that the env-gated live tests in
`tests.blood` run against; see the Development section of the package
README for the commands. To read real mail, call
`bloodstack_mail.imap_connect_login` with an `ImapConfig` inside the
same `provide` block, then thread the session through `imap_list`,
`imap_select`, `imap_search`, `imap_fetch`, and the management
operations (`imap_append`, `imap_store`, `imap_move`, `imap_idle`,
...).

See the package README for the full configuration tables.
