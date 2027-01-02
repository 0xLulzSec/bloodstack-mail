# Security Policy

`bloodstack-mail` (`bloodstack_mail`) — SMTP and IMAP client with MIME builder and DKIM in pure Blood: STARTTLS, implicit TLS, OAuth2, multi-message sessions.

This package follows the
[Bloodstack umbrella security policy](https://github.com/0xLulzSec/bloodstack/blob/main/SECURITY.md).
Where this file is stricter, this file wins for this package.

Blood is early pre-alpha, and this package inherits that reality.
This package uses Blood's TLS packages (`tls`, `tls.io`, `tls.awslc`)
for STARTTLS/implicit TLS and Blood cryptography for DKIM
(rsa-sha256 / ed25519-sha256) and AUTH mechanisms. That TLS and
cryptography are unaudited upstream; nothing here is audited or
certified.
Do not treat a green test or lint result from this package as a
security audit of your own code.

## Reporting a vulnerability

**Do not open a public issue for a security vulnerability.**

Report it privately through GitHub private vulnerability reporting
for this repository:
<https://github.com/0xLulzSec/bloodstack-mail/security/advisories/new>
or by email to <anonymous@rebirth666.com>.

A useful report includes:

- the package name and exact version, and the Blood toolchain version
  (`blood --version`);
- the affected component and the security property that fails;
- a minimal reproduction: code, configuration, and steps;
- the impact you observed, and the conditions needed to trigger it.

Please do not include real credentials, tokens, or private data from
third parties. Redact secrets and use synthetic values.

## Responsible disclosure

- Coordinated-disclosure window: **90 days** from the private report,
  or until a fix is released, whichever comes first. If a fix needs
  longer, maintainers will say so in the private thread and agree a
  new date with the reporter.
- Do not access, modify, or exfiltrate data that is not yours while
  testing. Test against your own installation and your own data.
- Do not run denial-of-service tests against infrastructure you do
  not own.
- Good-faith reporters are credited in the advisory and changelog,
  unless they ask not to be named.
- There is currently **no paid bug-bounty program**.

## What to expect from maintainers

Targets for an independently maintained project, not an SLA:

| Step | Target |
|---|---|
| Acknowledge a private report | within 7 days |
| Confirm or dispute the issue, with reasoning | within 14 days |
| Fix released, or a dated plan shared with the reporter | within 90 days |
| Public advisory with the fix | together with the fixed release |

## Supported versions

| Scope | Supported |
|---|---|
| This package | The **latest released version**, on the Blood toolchain version stated in its release notes. |
| Older releases | **Not supported.** Security fixes land in a new release; upgrade to the latest. |
| Unreleased branches and forks | Not supported. |
| Before the first tag | Only the current `main`; no version is labeled shipped. |
| Blood itself | Upstream — report toolchain vulnerabilities to the Blood project. |

## Declared surface

- Capabilities (`caps`): `[.Fs, .Net, .Random]` (`test_caps:
  [.Clock, .Env, .Stdio]` for its own tests only) — this package
  opens network connections and reads files (e.g. credentials,
  attachments, TLS material) only as the caller configures it
- FFI / native bridges: none declared in this package's own
  manifest (`ffi: Ffi {}`); its `tls.awslc` dependency is declared
  with `allow_ffi: true`, so native code enters through that
  dependency — see its policy
- Dependencies: Blood's own TLS packages only — `tls` (`caps: [.Fs]`),
  `tls.io` (`caps: [.Fs, .Net]`), `tls.awslc` (`caps: [.Fs, .Random]`,
  `allow_ffi: true`), as pinned in `package.blood`/`package.lock`
- External services / data leaving the machine: the SMTP/IMAP
  servers the caller configures — message content, credentials or
  OAuth2 tokens, and mailbox data go to those servers, over TLS
  when STARTTLS/implicit TLS is configured

Credentials and OAuth2 tokens are bearer secrets: supply them from
the caller's secret store, never hard-code them, and never send them
over a plaintext connection — if STARTTLS is not offered or TLS
verification fails, fail closed instead of falling back. DKIM
private keys sign as your domain; guard and rotate them like any
signing key. Inbound mail is untrusted input: headers, MIME parts,
and attachments must be treated as attacker-controlled by the
caller, and this package sending or fetching a message is not proof
of its sender's identity (SPF/DKIM/DMARC verification of inbound
mail is the receiving system's job, not claimed here).

Anything beyond this declared surface is a defect; report it as above.

## Scope

In scope: this package's code and its published release artifacts.
Out of scope: the Blood toolchain itself (report upstream),
third-party services this package merely connects to, and
vulnerabilities that require an attacker to already control the
machine, the deployment environment, or the application's own
secrets. When in doubt, report privately and let maintainers triage.
