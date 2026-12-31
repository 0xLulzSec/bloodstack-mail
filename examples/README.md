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

See the package README for the full configuration table.
