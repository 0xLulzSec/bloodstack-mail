#!/usr/bin/env python3
"""Local interop cross-checks for bloodstack-mail. Stdlib only.

Both directions, no external server or credential:

- Python `email` parses the exact MIME bytes Blood `build_mime`
  emits for the example message (asserted byte for byte in
  tests.blood) and checks subject, text/html alternatives and the
  base64 attachment payload.
- Blood decodes the RFC 2047 subject, address and attachment
  base64 that Python `email` produces below (fixtures in
  tests.blood).
- A local stdlib SMTP server (socketserver, loopback, plain) takes
  one message from Python `smtplib` and then one from Blood's
  env-gated live-send test; both DATA payloads are parsed back
  with `email`.
- Python `imaplib` logs in to the local mock IMAP server in this
  directory, selects INBOX, searches and fetches; Blood's
  env-gated live IMAP test then runs against a fresh instance of
  the same mock.

Limits: loopback plain-text fixtures only. TLS modes, real
providers and deliverability are not exercised here; the mock
servers are test fixtures, not part of the package.
"""

import imaplib
import os
import smtplib
import socket
import socketserver
import subprocess
import sys
import threading
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from pathlib import Path

CHECKS = []
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def check(name, cond):
    CHECKS.append(name)
    assert cond, name
    print(f"ok {name}")


# --- Blood-built MIME, parsed by Python email -----------------------
# Exact build_mime output for the main.blood example message;
# tests.blood asserts Blood still emits these bytes.
BLOOD_MIME = (
    'From: "Ana" <ana@example.com>\r\n'
    'To: "Budi" <budi@example.com>\r\n'
    "Subject: Halo dari Blood\r\n"
    "Date: Thu, 01 Jan 1970 00:00:00 +0000\r\n"
    "Message-ID: <contoh-1@example.com>\r\n"
    "MIME-Version: 1.0\r\n"
    'Content-Type: multipart/mixed; boundary="contoh-mixed"\r\n'
    "\r\n"
    "--contoh-mixed\r\n"
    'Content-Type: multipart/alternative; boundary="contoh-alt"\r\n'
    "\r\n"
    "--contoh-alt\r\n"
    "Content-Type: text/plain; charset=utf-8\r\n"
    "Content-Transfer-Encoding: 7bit\r\n"
    "\r\n"
    "Halo Budi,\r\n"
    "ini email teks biasa.\r\n"
    ".\r\n"
    "Baris titik di atas aman.\r\n"
    "--contoh-alt\r\n"
    "Content-Type: text/html; charset=utf-8\r\n"
    "Content-Transfer-Encoding: 7bit\r\n"
    "\r\n"
    "<p>Halo <b>Budi</b>, ini versi HTML.</p>\r\n"
    "--contoh-alt--\r\n"
    "--contoh-mixed\r\n"
    'Content-Type: text/plain; name="catatan.txt"\r\n'
    "Content-Transfer-Encoding: base64\r\n"
    'Content-Disposition: attachment; filename="catatan.txt"\r\n'
    "\r\n"
    "aXNpIGxhbXBpcmFuCg==\r\n"
    "--contoh-mixed--\r\n"
)

msg = BytesParser(policy=policy.default).parsebytes(BLOOD_MIME.encode())
check("blood-mime-subject", msg["Subject"] == "Halo dari Blood")
check("blood-mime-from", msg["From"].addresses[0].addr_spec == "ana@example.com")
text = msg.get_body(("plain",)).get_content()
check("blood-mime-text-dot-line", "\n.\n" in text.replace("\r\n", "\n"))
html = msg.get_body(("html",)).get_content()
check("blood-mime-html", "<b>Budi</b>" in html)
attachments = list(msg.iter_attachments())
check(
    "blood-mime-attachment",
    len(attachments) == 1
    and attachments[0].get_filename() == "catatan.txt"
    and attachments[0].get_payload(decode=True) == b"isi lampiran\n",
)

# --- Python-built fixtures Blood decodes (see tests.blood) ----------
py_msg = EmailMessage(policy=policy.SMTP)
py_msg["From"] = "Ana Putri <ana@example.com>"
py_msg["To"] = "Budi <budi@example.com>"
py_msg["Subject"] = "Halo é interop"
py_msg.set_content("Halo Budi,\nbaris kedua.\n")
py_msg.add_attachment(
    b"hello attachment\n", maintype="text", subtype="plain", filename="note.txt"
)
raw_subject = py_msg.as_string(policy=policy.SMTP).splitlines()[2]
print(f"python_subject_header={raw_subject}")
check(
    "python-subject-fixture",
    raw_subject == "Subject: Halo =?utf-8?q?=C3=A9?= interop",
)
check(
    "python-attachment-fixture",
    list(py_msg.iter_attachments())[0].get_payload().strip()
    == "aGVsbG8gYXR0YWNobWVudAo=",
)

# --- Local stdlib SMTP server: smtplib, then Blood ------------------
class SmtpHandler(socketserver.StreamRequestHandler):
    def handle(self):
        self.wfile.write(b"220 interop.example.com ready\r\n")
        data_lines = None
        while True:
            line = self.rfile.readline()
            if not line:
                return
            text = line.decode("utf-8", "replace").rstrip("\r\n")
            if data_lines is not None:
                if text == ".":
                    payload = "\r\n".join(data_lines) + "\r\n"
                    self.server.payloads.append(payload)
                    data_lines = None
                    self.wfile.write(b"250 queued\r\n")
                else:
                    data_lines.append(text[1:] if text.startswith("..") else text)
                continue
            verb = text.split(" ", 1)[0].upper()
            if verb in ("EHLO", "HELO"):
                self.wfile.write(b"250-interop.example.com\r\n250 SIZE 10485760\r\n")
            elif verb in ("MAIL", "RCPT", "RSET", "NOOP"):
                self.wfile.write(b"250 OK\r\n")
            elif verb == "DATA":
                data_lines = []
                self.wfile.write(b"354 end with <CR><LF>.<CR><LF>\r\n")
            elif verb == "QUIT":
                self.wfile.write(b"221 bye\r\n")
                return
            else:
                self.wfile.write(b"502 not implemented\r\n")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def blood_binary():
    candidate = Path.home() / ".blood" / "bin" / "blood"
    return str(candidate) if candidate.exists() else "blood"


smtp_port = free_port()
server = socketserver.ThreadingTCPServer(("127.0.0.1", smtp_port), SmtpHandler)
server.payloads = []
thread = threading.Thread(target=server.serve_forever, daemon=True)
thread.start()
try:
    with smtplib.SMTP("127.0.0.1", smtp_port, timeout=10) as client:
        client.send_message(py_msg)
    check("smtplib-to-local-server", len(server.payloads) == 1)
    received = BytesParser(policy=policy.default).parsebytes(
        server.payloads[0].encode()
    )
    check("smtplib-payload-parses", str(received["Subject"]) == "Halo é interop")

    env = dict(os.environ)
    env.update(
        MAIL_TEST_HOST="127.0.0.1",
        MAIL_TEST_PORT=str(smtp_port),
        MAIL_TEST_TLS="plain",
        MAIL_TEST_USER="",
        MAIL_TEST_PASS="",
    )
    run = subprocess.run(
        [blood_binary(), "test", "-k", "live send (env gated)"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
    )
    print(run.stdout.strip().splitlines()[-1] if run.stdout.strip() else run.stderr)
    check("blood-live-send-to-local-server", run.returncode == 0)
    check("blood-payload-captured", len(server.payloads) == 2)
    blood_received = BytesParser(policy=policy.default).parsebytes(
        server.payloads[1].encode()
    )
    check(
        "blood-payload-parses",
        str(blood_received["Subject"]) == "Hello"
        and blood_received["From"].addresses[0].addr_spec == "ana@example.com",
    )
finally:
    server.shutdown()
    server.server_close()

# --- imaplib against the local mock, then Blood against a fresh one -
def start_mock_imap():
    port = free_port()
    proc = subprocess.Popen(
        [sys.executable, str(HERE / "mock_imap.py"), "--port", str(port),
         "--mode", "plain"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    assert proc.stdout is not None
    banner = proc.stdout.readline()
    assert "mock imap" in banner, banner
    return proc, port


proc, imap_port = start_mock_imap()
try:
    with imaplib.IMAP4("127.0.0.1", imap_port, timeout=10) as client:
        typ, _ = client.login("ana@example.com", "secret")
        check("imaplib-login", typ == "OK")
        typ, data = client.select("INBOX")
        check("imaplib-select", typ == "OK" and data == [b"2"])
        typ, data = client.search(None, "ALL")
        check("imaplib-search", typ == "OK" and data == [b"1 2"])
        typ, data = client.fetch("1", "(BODY[HEADER])")
        header = data[0][1].decode() if data and isinstance(data[0], tuple) else ""
        check("imaplib-fetch-header", typ == "OK" and "Subject: Halo dari mock" in header)
        client.logout()
finally:
    proc.wait(timeout=10)

proc, imap_port = start_mock_imap()
try:
    env = dict(os.environ)
    env.update(
        IMAP_TEST_HOST="127.0.0.1",
        IMAP_TEST_PORT=str(imap_port),
        IMAP_TEST_TLS="plain",
    )
    run = subprocess.run(
        [blood_binary(), "test", "-k", "imap live against mock"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
    )
    print(run.stdout.strip().splitlines()[-1] if run.stdout.strip() else run.stderr)
    check("blood-live-imap-against-mock", run.returncode == 0)
finally:
    proc.wait(timeout=10)

print(f"interop_check mail: {len(CHECKS)} checks passed")
