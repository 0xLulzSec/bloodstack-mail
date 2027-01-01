#!/usr/bin/env python3
"""Local mock SMTP server for testing bloodstack-mail.

Stdlib only, one connection, then exit. Modes:

    python3 examples/mock_smtp.py --port 10025 --mode plain --out /tmp/smtp.json
    python3 examples/mock_smtp.py --port 10465 --mode implicit \\
        --cert cert.pem --key key.pem --out /tmp/smtp.json
    python3 examples/mock_smtp.py --port 10025 --mode starttls \\
        --cert cert.pem --key key.pem --out /tmp/smtp.json

AUTH PLAIN, LOGIN, CRAM-MD5, SCRAM-SHA-256, XOAUTH2 and
OAUTHBEARER are accepted; PIPELINING is advertised
for --user with --password / --token. Any number of messages may
be sent on the connection (RSET between them). On exit a JSON
record {auth, commands, messages} is written to --out so tests
can prove one connection carried every message and inspect the
DATA payloads (for example for a DKIM-Signature header).
"""

import argparse
import base64
import hashlib
import hmac
import json
import socket
import ssl
import sys

CRAM_CHALLENGE = "<12345.6789@mock.example.com>"
def scram_server_exchange(initial_b64, user, password):
    """Verify a SCRAM-SHA-256 client-first; return
    (server_first_b64, finish) where finish(client_final_b64)
    returns (ok, server_final_b64). Fixed mock salt/nonce."""
    try:
        first = base64.b64decode(initial_b64).decode()
        assert first.startswith("n,,n=")
        bare = first[3:]
        attrs = dict(p.split("=", 1) for p in bare.split(","))
        assert attrs["n"] == user
        client_nonce = attrs["r"]
    except Exception:
        return None, None
    salt = b"mock-salt-123456"
    iterations = 4096
    full_nonce = client_nonce + "mockservernonce"
    server_first = (
        f"r={full_nonce},s={base64.b64encode(salt).decode()},i={iterations}"
    )
    salted = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    client_key = hmac.new(salted, b"Client Key", hashlib.sha256).digest()
    stored_key = hashlib.sha256(client_key).digest()
    server_key = hmac.new(salted, b"Server Key", hashlib.sha256).digest()
    auth_message = f"{bare},{server_first},c=biws,r={full_nonce}".encode()
    client_sig = hmac.new(stored_key, auth_message, hashlib.sha256).digest()
    want_proof = bytes(a ^ b for a, b in zip(client_key, client_sig))
    server_sig = hmac.new(server_key, auth_message, hashlib.sha256).digest()

    def finish(client_final_b64):
        try:
            final = base64.b64decode(client_final_b64).decode()
            proof = base64.b64decode(final.rsplit(",p=", 1)[1])
        except Exception:
            return False, ""
        ok = hmac.compare_digest(proof, want_proof)
        verifier = base64.b64encode(
            f"v={base64.b64encode(server_sig).decode()}".encode()
        ).decode()
        return ok, verifier

    return base64.b64encode(server_first.encode()).decode(), finish




class Session:
    def __init__(self, conn, args):
        self.conn = conn
        self.args = args
        self.secure = args.mode == "implicit"
        self.buf = b""
        self.auth = ""
        self.commands = []
        self.messages = []
        self.mail_from = ""
        self.rcpts = []

    def send(self, text):
        self.conn.sendall(text.encode())

    def readline(self):
        while b"\r\n" not in self.buf:
            chunk = self.conn.recv(65536)
            if not chunk:
                return None
            self.buf += chunk
        line, self.buf = self.buf.split(b"\r\n", 1)
        return line.decode("utf-8", "replace")

    def read_data(self):
        lines = []
        while True:
            line = self.readline()
            if line is None:
                return None
            if line == ".":
                return "\r\n".join(lines) + "\r\n"
            if line.startswith(".."):
                line = line[1:]
            lines.append(line)

    def wrap_tls(self):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(self.args.cert, self.args.key)
        self.conn = ctx.wrap_socket(self.conn, server_side=True)
        self.secure = True
        self.buf = b""

    def check_oauth(self, mech, encoded):
        try:
            raw = base64.b64decode(encoded)
        except Exception:
            return False
        want = f"auth=Bearer {self.args.token}".encode()
        return want in raw and self.args.user.encode() in raw

    def run(self):
        self.send("220 mock.example.com ready\r\n")
        while True:
            line = self.readline()
            if line is None:
                return
            verb = line.split(" ", 1)[0].upper()
            # Never record credential material.
            if verb == "AUTH":
                parts = line.split(" ")
                self.commands.append("AUTH " + (parts[1].upper() if len(parts) > 1 else ""))
            else:
                self.commands.append(line)
            if verb in ("EHLO", "HELO"):
                caps = ["250-mock.example.com"]
                if not self.secure and self.args.mode == "starttls":
                    caps.append("250-STARTTLS")
                caps.append("250-AUTH PLAIN LOGIN CRAM-MD5 SCRAM-SHA-256 XOAUTH2 OAUTHBEARER")
                caps.append("250-PIPELINING")
                caps.append("250 SIZE 10485760")
                self.send("\r\n".join(caps) + "\r\n")
            elif verb == "STARTTLS":
                if self.secure or self.args.mode != "starttls":
                    self.send("454 TLS not available\r\n")
                else:
                    self.send("220 ready to start TLS\r\n")
                    self.wrap_tls()
            elif verb == "AUTH":
                self.handle_auth(line)
            elif verb == "MAIL":
                self.mail_from = line
                self.rcpts = []
                self.send("250 OK\r\n")
            elif verb == "RCPT":
                if "bad@" in line:
                    self.send("550 no such user\r\n")
                else:
                    self.rcpts.append(line)
                    self.send("250 OK\r\n")
            elif verb == "DATA":
                if not self.rcpts:
                    self.send("503 need RCPT first\r\n")
                    continue
                self.send("354 end with <CR><LF>.<CR><LF>\r\n")
                data = self.read_data()
                if data is None:
                    return
                self.messages.append(
                    {"mail_from": self.mail_from, "rcpts": self.rcpts, "data": data}
                )
                self.mail_from = ""
                self.rcpts = []
                self.send(f"250 queued as {len(self.messages)}\r\n")
            elif verb == "RSET":
                self.mail_from = ""
                self.rcpts = []
                self.send("250 OK\r\n")
            elif verb == "NOOP":
                self.send("250 OK\r\n")
            elif verb == "QUIT":
                self.send("221 bye\r\n")
                return
            else:
                self.send("502 command not implemented\r\n")

    def handle_auth(self, line):
        parts = line.split(" ")
        mech = parts[1].upper() if len(parts) > 1 else ""
        initial = parts[2] if len(parts) > 2 else ""
        if mech == "PLAIN":
            raw = base64.b64decode(initial).decode("utf-8", "replace")
            ok = raw == f"\0{self.args.user}\0{self.args.password}"
            self.finish_auth(mech, ok)
        elif mech == "LOGIN":
            self.send("334 VXNlcm5hbWU6\r\n")
            user = base64.b64decode(self.readline() or "").decode("utf-8", "replace")
            self.send("334 UGFzc3dvcmQ6\r\n")
            password = base64.b64decode(self.readline() or "").decode("utf-8", "replace")
            self.finish_auth(mech, user == self.args.user and password == self.args.password)
        elif mech == "CRAM-MD5":
            challenge = base64.b64encode(CRAM_CHALLENGE.encode()).decode()
            self.send(f"334 {challenge}\r\n")
            reply = base64.b64decode(self.readline() or "").decode("utf-8", "replace")
            digest = hmac.new(
                self.args.password.encode(), CRAM_CHALLENGE.encode(), hashlib.md5
            ).hexdigest()
            self.finish_auth(mech, reply == f"{self.args.user} {digest}")
        elif mech == "SCRAM-SHA-256":
            server_first, finish = scram_server_exchange(
                initial, self.args.user, self.args.password)
            if finish is None:
                self.send("535 authentication failed\r\n")
                return
            self.send(f"334 {server_first}\r\n")
            ok, verifier = finish(self.readline() or "")
            self.send(f"334 {verifier}\r\n")
            self.readline()  # empty line ends the exchange
            self.finish_auth(mech, ok)
        elif mech in ("XOAUTH2", "OAUTHBEARER"):
            if self.check_oauth(mech, initial):
                self.finish_auth(mech, True)
            else:
                error = base64.b64encode(
                    b'{"status":"401","schemes":"bearer","scope":"mail"}'
                ).decode()
                self.send(f"334 {error}\r\n")
                self.readline()  # empty line ends the exchange
                self.finish_auth(mech, False)
        else:
            self.send("504 mechanism not supported\r\n")

    def finish_auth(self, mech, ok):
        if ok:
            self.auth = mech
            self.send("235 authentication successful\r\n")
        else:
            self.send("535 authentication failed\r\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=10025)
    ap.add_argument("--mode", choices=["plain", "implicit", "starttls"], default="plain")
    ap.add_argument("--cert", default="")
    ap.add_argument("--key", default="")
    ap.add_argument("--user", default="ana@example.com")
    ap.add_argument("--password", default="secret")
    ap.add_argument("--token", default="test-token")
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    if args.mode != "plain" and not (args.cert and args.key):
        sys.exit("--cert and --key are required for TLS modes")

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", args.port))
    srv.listen(1)
    print(f"mock smtp {args.mode} on 127.0.0.1:{args.port}", flush=True)
    conn, _ = srv.accept()
    if args.mode == "implicit":
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(args.cert, args.key)
        conn = ctx.wrap_socket(conn, server_side=True)
    session = Session(conn, args)
    try:
        session.run()
    finally:
        if args.out:
            with open(args.out, "w") as fh:
                json.dump(
                    {
                        "auth": session.auth,
                        "commands": session.commands,
                        "messages": session.messages,
                    },
                    fh,
                )
        try:
            conn.close()
        except OSError:
            pass
        srv.close()


if __name__ == "__main__":
    main()
