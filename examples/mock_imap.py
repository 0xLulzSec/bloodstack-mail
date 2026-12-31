#!/usr/bin/env python3
"""Local mock IMAP server for testing bloodstack-mail.

Stdlib only, one connection, then exit. Modes:

    python3 examples/mock_imap.py --port 10143 --mode plain
    python3 examples/mock_imap.py --port 10993 --mode implicit \
        --cert cert.pem --key key.pem
    python3 examples/mock_imap.py --port 10143 --mode starttls \
        --cert cert.pem --key key.pem

Login accepts --user/--password (defaults ana@example.com/secret).
The mailbox holds two messages; SEARCH, FETCH (headers/body/full),
LIST, SELECT and EXAMINE answer from fixed data. Before TLS the
capability list carries STARTTLS and LOGINDISABLED (starttls mode)
so clients can prove they upgrade before sending credentials.
"""

import argparse
import socket
import ssl
import sys

MESSAGES = [
    {
        "uid": 101,
        "flags": r"\Seen",
        "headers": (
            "From: Ana <ana@example.com>\r\n"
            "To: Budi <budi@example.com>\r\n"
            "Subject: Halo dari mock\r\n"
            "Date: Thu, 01 Jan 1970 00:00:00 +0000\r\n"
            "\r\n"
        ),
        "body": "Halo Budi,\r\nini isi pesan pertama.\r\n",
    },
    {
        "uid": 102,
        "flags": "",
        "headers": (
            "From: Citra <citra@example.com>\r\n"
            "To: Budi <budi@example.com>\r\n"
            "Subject: Pesan kedua\r\n"
            "X-Long: baris pertama\r\n"
            "\tlanjutan baris\r\n"
            "\r\n"
        ),
        "body": "Isi kedua.\r\na001 OK bukan penutup\r\n{5}\r\nbukan literal\r\n",
    },
]


def seq_set(text, uid_mode):
    """Expand '1', '1:2', '1,2', '1:*' to message indexes."""
    out = []
    for part in text.split(","):
        if ":" in part:
            lo, hi = part.split(":", 1)
            lo = int(lo)
            hi = 10**9 if hi == "*" else int(hi)
            for i, msg in enumerate(MESSAGES):
                key = msg["uid"] if uid_mode else i + 1
                if lo <= key <= hi:
                    out.append(i)
        else:
            want = int(part)
            for i, msg in enumerate(MESSAGES):
                key = msg["uid"] if uid_mode else i + 1
                if key == want:
                    out.append(i)
    return out


class Session:
    def __init__(self, conn, args):
        self.conn = conn
        self.args = args
        self.secure = args.mode == "implicit"
        self.buf = b""

    def send(self, text):
        self.conn.sendall(text.encode())

    def readline(self):
        while b"\r\n" not in self.buf:
            chunk = self.conn.recv(4096)
            if not chunk:
                return None
            self.buf += chunk
        line, self.buf = self.buf.split(b"\r\n", 1)
        return line.decode("utf-8", "replace")

    def capabilities(self):
        caps = "IMAP4rev1 UIDPLUS"
        if not self.secure and self.args.mode == "starttls":
            caps += " STARTTLS LOGINDISABLED"
        return caps

    def wrap_tls(self):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(self.args.cert, self.args.key)
        self.conn = ctx.wrap_socket(self.conn, server_side=True)
        self.secure = True
        self.buf = b""

    def run(self):
        self.send("* OK [CAPABILITY IMAP4rev1] mock imap ready\r\n")
        while True:
            line = self.readline()
            if line is None:
                return
            parts = line.split(" ", 2)
            if len(parts) < 2:
                self.send("* BAD cannot parse\r\n")
                continue
            tag, verb = parts[0], parts[1].upper()
            rest = parts[2] if len(parts) > 2 else ""
            uid_mode = False
            if verb == "UID" and rest:
                sub = rest.split(" ", 1)
                verb = sub[0].upper()
                rest = sub[1] if len(sub) > 1 else ""
                uid_mode = True

            if verb == "CAPABILITY":
                self.send(f"* CAPABILITY {self.capabilities()}\r\n")
                self.send(f"{tag} OK capability done\r\n")
            elif verb == "STARTTLS":
                if self.secure or self.args.mode != "starttls":
                    self.send(f"{tag} BAD starttls not available\r\n")
                else:
                    self.send(f"{tag} OK begin tls\r\n")
                    self.wrap_tls()
            elif verb == "LOGIN":
                want = f'"{self.args.user}" "{self.args.password}"'
                if rest == want:
                    self.send(f"{tag} OK login done\r\n")
                else:
                    self.send(f"{tag} NO login failed\r\n")
            elif verb == "LIST":
                self.send('* LIST (\\HasNoChildren) "/" "INBOX"\r\n')
                self.send('* LIST (\\HasNoChildren) "/" "Sent Items"\r\n')
                self.send('* LIST (\\HasChildren) "/" "Archive"\r\n')
                self.send(f"{tag} OK list done\r\n")
            elif verb in ("SELECT", "EXAMINE"):
                self.send("* 2 EXISTS\r\n")
                self.send("* 1 RECENT\r\n")
                self.send("* FLAGS (\\Answered \\Seen \\Deleted)\r\n")
                self.send("* OK [UIDVALIDITY 42] uids valid\r\n")
                self.send("* OK [UIDNEXT 103] next uid\r\n")
                self.send("* OK [UNSEEN 2] first unseen\r\n")
                mode = "[READ-ONLY]" if verb == "EXAMINE" else "[READ-WRITE]"
                self.send(f"{tag} OK {mode} select done\r\n")
            elif verb == "SEARCH":
                crit = rest.upper()
                if "UNSEEN" in crit:
                    hits = [MESSAGES[1]["uid"] if uid_mode else 2]
                elif "FROM" in crit:
                    hits = [MESSAGES[0]["uid"] if uid_mode else 1]
                else:
                    hits = [
                        m["uid"] if uid_mode else i + 1
                        for i, m in enumerate(MESSAGES)
                    ]
                self.send("* SEARCH " + " ".join(str(h) for h in hits) + "\r\n")
                self.send(f"{tag} OK search done\r\n")
            elif verb == "FETCH":
                fields = rest.split(" ", 1)
                indexes = seq_set(fields[0], uid_mode)
                items = fields[1].upper() if len(fields) > 1 else ""
                for i in indexes:
                    msg = MESSAGES[i]
                    if "BODY.PEEK[HEADER]" in items or "BODY[HEADER]" in items:
                        payload, name = msg["headers"], "BODY[HEADER]"
                    elif "BODY.PEEK[TEXT]" in items or "BODY[TEXT]" in items:
                        payload, name = msg["body"], "BODY[TEXT]"
                    else:
                        payload, name = msg["headers"] + msg["body"], "BODY[]"
                    data = payload.encode()
                    self.send(
                        f"* {i + 1} FETCH (UID {msg['uid']} "
                        f"FLAGS ({msg['flags']}) {name} {{{len(data)}}}\r\n"
                    )
                    self.conn.sendall(data)
                    self.send(")\r\n")
                self.send(f"{tag} OK fetch done\r\n")
            elif verb == "NOOP":
                self.send(f"{tag} OK noop done\r\n")
            elif verb == "LOGOUT":
                self.send("* BYE mock logging out\r\n")
                self.send(f"{tag} OK logout done\r\n")
                return
            else:
                self.send(f"{tag} BAD unknown command {verb}\r\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=10143)
    ap.add_argument("--mode", choices=["plain", "implicit", "starttls"], default="plain")
    ap.add_argument("--cert", default="")
    ap.add_argument("--key", default="")
    ap.add_argument("--user", default="ana@example.com")
    ap.add_argument("--password", default="secret")
    args = ap.parse_args()
    if args.mode != "plain" and not (args.cert and args.key):
        sys.exit("--cert and --key are required for TLS modes")

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", args.port))
    srv.listen(1)
    print(f"mock imap {args.mode} on 127.0.0.1:{args.port}", flush=True)
    conn, _ = srv.accept()
    if args.mode == "implicit":
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(args.cert, args.key)
        conn = ctx.wrap_socket(conn, server_side=True)
    try:
        Session(conn, args).run()
    finally:
        try:
            conn.close()
        except OSError:
            pass
        srv.close()


if __name__ == "__main__":
    main()
