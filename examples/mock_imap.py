#!/usr/bin/env python3
"""Local mock IMAP server for testing bloodstack-mail.

Stdlib only, one connection, then exit. Modes:

    python3 examples/mock_imap.py --port 10143 --mode plain
    python3 examples/mock_imap.py --port 10993 --mode implicit \\
        --cert cert.pem --key key.pem
    python3 examples/mock_imap.py --port 10143 --mode starttls \\
        --cert cert.pem --key key.pem

Login accepts --user/--password (defaults ana@example.com/secret);
AUTHENTICATE XOAUTH2/OAUTHBEARER accept --token, CRAM-MD5 the
password. The mailbox starts with two messages and is mutable:
APPEND, STORE, COPY, MOVE, EXPUNGE, CREATE/DELETE/RENAME,
STATUS and IDLE all operate on it. SEARCH and FETCH
(headers/body/full/envelope/structure) answer from the same data.
Before TLS the capability list carries STARTTLS and LOGINDISABLED
(starttls mode) so clients can prove they upgrade before sending
credentials.
"""

import argparse
import base64
import hashlib
import hmac
import re
import socket
import ssl
import sys

CRAM_CHALLENGE = "<98765.4321@mock.example.com>"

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



def fresh_messages():
    return [
        {
            "uid": 101,
            "flags": [r"\Seen"],
            "headers": (
                "From: Ana <ana@example.com>\r\n"
                "To: Budi <budi@example.com>\r\n"
                "Subject: Halo dari mock\r\n"
                "Date: Thu, 01 Jan 1970 00:00:00 +0000\r\n"
                "\r\n"
            ),
            "body": "Halo Budi,\r\nini isi pesan pertama.\r\n",
            "envelope": (
                '("Thu, 01 Jan 1970 00:00:00 +0000" "Halo dari mock" '
                '(("Ana" NIL "ana" "example.com")) '
                '(("Ana" NIL "ana" "example.com")) '
                '(("Ana" NIL "ana" "example.com")) '
                '(("Budi" NIL "budi" "example.com")) NIL NIL NIL '
                '"<t1@example.com>")'
            ),
            "structure": (
                '("text" "plain" ("charset" "utf-8") NIL NIL "7bit" 42 2 '
                "NIL NIL NIL)"
            ),
        },
        {
            "uid": 102,
            "flags": [],
            "headers": (
                "From: Citra <citra@example.com>\r\n"
                "To: Budi <budi@example.com>\r\n"
                "Subject: Pesan kedua\r\n"
                "X-Long: baris pertama\r\n"
                "\tlanjutan baris\r\n"
                "\r\n"
            ),
            "body": "Isi kedua.\r\na001 OK bukan penutup\r\n{5}\r\nbukan literal\r\n",
            "envelope": (
                '("Thu, 01 Jan 1970 00:01:00 +0000" '
                '"=?UTF-8?B?UGVzYW4ga2VkdWE=?=" '
                '(("Citra" NIL "citra" "example.com")) '
                '(("Citra" NIL "citra" "example.com")) '
                '(("Citra" NIL "citra" "example.com")) '
                '(("Budi" NIL "budi" "example.com")) NIL NIL NIL '
                '"<t2@example.com>")'
            ),
            "structure": (
                '(("text" "plain" ("charset" "utf-8") NIL NIL "7bit" 60 4 '
                "NIL NIL NIL)"
                '("application" "pdf" ("name" "laporan.pdf") NIL NIL '
                '"base64" 1234 NIL ("attachment" '
                '("filename" "laporan.pdf")) NIL) "mixed" '
                '("boundary" "abc") NIL NIL)'
            ),
        },
    ]


class Session:
    def __init__(self, conn, args):
        self.conn = conn
        self.args = args
        self.secure = args.mode == "implicit"
        self.buf = b""
        self.messages = fresh_messages()
        self.mailboxes = ["INBOX", "Sent Items", "Archive"]
        self.next_uid = 103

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

    def read_exact(self, count):
        while len(self.buf) < count:
            chunk = self.conn.recv(65536)
            if not chunk:
                return None
            self.buf += chunk
        data, self.buf = self.buf[:count], self.buf[count:]
        return data

    def capabilities(self):
        caps = (
            "IMAP4rev1 UIDPLUS IDLE MOVE "
            "AUTH=XOAUTH2 AUTH=OAUTHBEARER AUTH=CRAM-MD5 AUTH=SCRAM-SHA-256"
        )
        if not self.secure and self.args.mode == "starttls":
            caps += " STARTTLS LOGINDISABLED"
        return caps

    def wrap_tls(self):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(self.args.cert, self.args.key)
        self.conn = ctx.wrap_socket(self.conn, server_side=True)
        self.secure = True
        self.buf = b""

    def seq_set(self, text, uid_mode):
        out = []
        for part in text.split(","):
            if ":" in part:
                lo, hi = part.split(":", 1)
                lo = int(lo)
                hi = 10**9 if hi == "*" else int(hi)
                for i, msg in enumerate(self.messages):
                    key = msg["uid"] if uid_mode else i + 1
                    if lo <= key <= hi:
                        out.append(i)
            else:
                want = int(part)
                for i, msg in enumerate(self.messages):
                    key = msg["uid"] if uid_mode else i + 1
                    if key == want:
                        out.append(i)
        return out

    def quoted(self, rest):
        """All quoted strings in rest, unescaped."""
        return [m.replace('\\"', '"').replace("\\\\", "\\")
                for m in re.findall(r'"((?:[^"\\]|\\.)*)"', rest)]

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
                # Accept quoted (this package) and atom/quoted mixes
                # (Python imaplib sends the user as an atom).
                fields = self.quoted(rest)
                if len(fields) < 2:
                    fields = [f.strip('"') for f in rest.split(" ")]
                if fields[:2] == [self.args.user, self.args.password]:
                    self.send(f"{tag} OK login done\r\n")
                else:
                    self.send(f"{tag} NO login failed\r\n")
            elif verb == "AUTHENTICATE":
                self.handle_authenticate(tag, rest)
            elif verb == "LIST":
                for name in self.mailboxes:
                    self.send(f'* LIST (\\HasNoChildren) "/" "{name}"\r\n')
                self.send(f"{tag} OK list done\r\n")
            elif verb in ("SELECT", "EXAMINE"):
                unseen = [i + 1 for i, m in enumerate(self.messages)
                          if r"\Seen" not in m["flags"]]
                self.send(f"* {len(self.messages)} EXISTS\r\n")
                self.send("* 1 RECENT\r\n")
                self.send("* FLAGS (\\Answered \\Seen \\Deleted)\r\n")
                self.send("* OK [UIDVALIDITY 42] uids valid\r\n")
                self.send(f"* OK [UIDNEXT {self.next_uid}] next uid\r\n")
                if unseen:
                    self.send(f"* OK [UNSEEN {unseen[0]}] first unseen\r\n")
                mode = "[READ-ONLY]" if verb == "EXAMINE" else "[READ-WRITE]"
                self.send(f"{tag} OK {mode} select done\r\n")
            elif verb == "STATUS":
                names = self.quoted(rest)
                name = names[0] if names else "INBOX"
                unseen = sum(1 for m in self.messages if r"\Seen" not in m["flags"])
                self.send(
                    f'* STATUS "{name}" (MESSAGES {len(self.messages)} '
                    f"RECENT 1 UIDNEXT {self.next_uid} UIDVALIDITY 42 "
                    f"UNSEEN {unseen})\r\n"
                )
                self.send(f"{tag} OK status done\r\n")
            elif verb == "SEARCH":
                crit = rest.upper()
                if "UNSEEN" in crit:
                    hits = [m["uid"] if uid_mode else i + 1
                            for i, m in enumerate(self.messages)
                            if r"\Seen" not in m["flags"]]
                elif "FROM" in crit:
                    hits = [self.messages[0]["uid"] if uid_mode else 1]
                else:
                    hits = [m["uid"] if uid_mode else i + 1
                            for i, m in enumerate(self.messages)]
                self.send("* SEARCH" + "".join(f" {h}" for h in hits) + "\r\n")
                self.send(f"{tag} OK search done\r\n")
            elif verb == "FETCH":
                self.handle_fetch(tag, rest, uid_mode)
            elif verb == "STORE":
                self.handle_store(tag, rest, uid_mode)
            elif verb in ("COPY", "MOVE"):
                fields = rest.split(" ", 1)
                indexes = self.seq_set(fields[0], uid_mode)
                if verb == "MOVE":
                    for i in sorted(indexes, reverse=True):
                        del self.messages[i]
                self.send(f"{tag} OK {verb.lower()} done\r\n")
            elif verb == "EXPUNGE":
                if uid_mode:
                    indexes = set(self.seq_set(rest.strip(), True))
                    removed = [i for i in sorted(indexes)
                               if r"\Deleted" in self.messages[i]["flags"]]
                else:
                    removed = [i for i, m in enumerate(self.messages)
                               if r"\Deleted" in m["flags"]]
                for i in sorted(removed, reverse=True):
                    self.send(f"* {i + 1} EXPUNGE\r\n")
                    del self.messages[i]
                self.send(f"{tag} OK expunge done\r\n")
            elif verb == "APPEND":
                self.handle_append(tag, rest)
            elif verb == "CREATE":
                names = self.quoted(rest)
                if names and names[0] not in self.mailboxes:
                    self.mailboxes.append(names[0])
                self.send(f"{tag} OK create done\r\n")
            elif verb == "DELETE":
                names = self.quoted(rest)
                if names and names[0] in self.mailboxes:
                    self.mailboxes.remove(names[0])
                self.send(f"{tag} OK delete done\r\n")
            elif verb == "RENAME":
                names = self.quoted(rest)
                if len(names) >= 2 and names[0] in self.mailboxes:
                    self.mailboxes[self.mailboxes.index(names[0])] = names[1]
                self.send(f"{tag} OK rename done\r\n")
            elif verb in ("SUBSCRIBE", "UNSUBSCRIBE", "CLOSE"):
                self.send(f"{tag} OK {verb.lower()} done\r\n")
            elif verb == "IDLE":
                self.send("+ idling\r\n")
                self.send(f"* {len(self.messages)} EXISTS\r\n")
                line2 = self.readline()
                if line2 is None:
                    return
                self.send(f"{tag} OK idle done\r\n")
            elif verb == "NOOP":
                self.send(f"{tag} OK noop done\r\n")
            elif verb == "LOGOUT":
                self.send("* BYE mock logging out\r\n")
                self.send(f"{tag} OK logout done\r\n")
                return
            else:
                self.send(f"{tag} BAD unknown command {verb}\r\n")

    def handle_authenticate(self, tag, rest):
        parts = rest.split(" ")
        mech = parts[0].upper()
        initial = parts[1] if len(parts) > 1 else ""
        if mech in ("XOAUTH2", "OAUTHBEARER"):
            try:
                raw = base64.b64decode(initial)
            except Exception:
                raw = b""
            ok = (f"auth=Bearer {self.args.token}".encode() in raw
                  and self.args.user.encode() in raw)
            if ok:
                self.send(f"{tag} OK authenticate done\r\n")
            else:
                error = base64.b64encode(
                    b'{"status":"401","schemes":"bearer","scope":"mail"}'
                ).decode()
                self.send(f"+ {error}\r\n")
                self.readline()
                self.send(f"{tag} NO authenticate failed\r\n")
        elif mech == "CRAM-MD5":
            challenge = base64.b64encode(CRAM_CHALLENGE.encode()).decode()
            self.send(f"+ {challenge}\r\n")
            reply = base64.b64decode(self.readline() or "").decode("utf-8", "replace")
            digest = hmac.new(
                self.args.password.encode(), CRAM_CHALLENGE.encode(), hashlib.md5
            ).hexdigest()
            if reply == f"{self.args.user} {digest}":
                self.send(f"{tag} OK authenticate done\r\n")
            else:
                self.send(f"{tag} NO authenticate failed\r\n")
        elif mech == "SCRAM-SHA-256":
            server_first, finish = scram_server_exchange(
                initial, self.args.user, self.args.password)
            if finish is None:
                self.send(f"{tag} NO authenticate failed\r\n")
                return
            self.send(f"+ {server_first}\r\n")
            ok, verifier = finish(self.readline() or "")
            self.send(f"+ {verifier}\r\n")
            self.readline()  # empty line ends the exchange
            if ok:
                self.send(f"{tag} OK authenticate done\r\n")
            else:
                self.send(f"{tag} NO authenticate failed\r\n")
        else:
            self.send(f"{tag} BAD unknown mechanism\r\n")

    def handle_fetch(self, tag, rest, uid_mode):
        fields = rest.split(" ", 1)
        indexes = self.seq_set(fields[0], uid_mode)
        items = fields[1].upper() if len(fields) > 1 else ""
        for i in indexes:
            msg = self.messages[i]
            size = len((msg["headers"] + msg["body"]).encode())
            flags = " ".join(msg["flags"])
            head = f"* {i + 1} FETCH (UID {msg['uid']} FLAGS ({flags}) RFC822.SIZE {size} "
            if "ENVELOPE" in items:
                self.send(head + f"ENVELOPE {msg['envelope']})\r\n")
            elif "BODYSTRUCTURE" in items:
                self.send(head + f"BODYSTRUCTURE {msg['structure']})\r\n")
            else:
                if "BODY.PEEK[HEADER]" in items or "BODY[HEADER]" in items:
                    payload, name = msg["headers"], "BODY[HEADER]"
                elif "BODY.PEEK[TEXT]" in items or "BODY[TEXT]" in items:
                    payload, name = msg["body"], "BODY[TEXT]"
                else:
                    payload, name = msg["headers"] + msg["body"], "BODY[]"
                data = payload.encode()
                self.send(head + f"{name} {{{len(data)}}}\r\n")
                self.conn.sendall(data)
                self.send(")\r\n")
        self.send(f"{tag} OK fetch done\r\n")

    def handle_store(self, tag, rest, uid_mode):
        m = re.match(r"(\S+) ([+-]?FLAGS)(\.SILENT)? \(([^)]*)\)", rest, re.I)
        if not m:
            self.send(f"{tag} BAD store syntax\r\n")
            return
        indexes = self.seq_set(m.group(1), uid_mode)
        mode = m.group(2).upper()
        silent = bool(m.group(3))
        flags = [f for f in m.group(4).split(" ") if f]
        for i in indexes:
            msg = self.messages[i]
            if mode == "+FLAGS":
                for f in flags:
                    if f not in msg["flags"]:
                        msg["flags"].append(f)
            elif mode == "-FLAGS":
                msg["flags"] = [f for f in msg["flags"] if f not in flags]
            else:
                msg["flags"] = list(flags)
            if not silent:
                self.send(
                    f"* {i + 1} FETCH (UID {msg['uid']} "
                    f"FLAGS ({' '.join(msg['flags'])}))\r\n"
                )
        self.send(f"{tag} OK store done\r\n")

    def handle_append(self, tag, rest):
        m = re.search(r"\{(\d+)\}$", rest)
        if not m:
            self.send(f"{tag} BAD append needs a literal\r\n")
            return
        size = int(m.group(1))
        flags_match = re.search(r"\(([^)]*)\)", rest)
        flags = flags_match.group(1).split(" ") if flags_match else []
        flags = [f for f in flags if f]
        self.send("+ ready for literal\r\n")
        data = self.read_exact(size)
        if data is None:
            return
        self.readline()  # trailing CRLF after the literal
        text = data.decode("utf-8", "replace")
        head, _, body = text.partition("\r\n\r\n")
        uid = self.next_uid
        self.next_uid += 1
        subject = ""
        for line in head.split("\r\n"):
            if line.lower().startswith("subject:"):
                subject = line.split(":", 1)[1].strip()
        self.messages.append(
            {
                "uid": uid,
                "flags": flags,
                "headers": head + "\r\n\r\n",
                "body": body,
                "envelope": (
                    f'(NIL "{subject}" NIL NIL NIL NIL NIL NIL NIL '
                    f'"<appended-{uid}@example.com>")'
                ),
                "structure": (
                    '("text" "plain" ("charset" "utf-8") NIL NIL '
                    f'"7bit" {len(body.encode())} 1 NIL NIL NIL)'
                ),
            }
        )
        self.send(f"{tag} OK [APPENDUID 42 {uid}] append done\r\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=10143)
    ap.add_argument("--mode", choices=["plain", "implicit", "starttls"], default="plain")
    ap.add_argument("--cert", default="")
    ap.add_argument("--key", default="")
    ap.add_argument("--user", default="ana@example.com")
    ap.add_argument("--password", default="secret")
    ap.add_argument("--token", default="test-token")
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
