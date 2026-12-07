#!/usr/bin/env python3
"""NOVA Parfums store: web server + REST API + SQLite. No third-party packages needed."""
import hashlib, hmac, json, mimetypes, os, re, secrets, sqlite3, sys, time
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).parent
PUBLIC = ROOT / "public"
DB_PATH = os.environ.get("NOVA_DB", str(ROOT / "nova.db"))
PORT = int(os.environ.get("PORT", 8000))
SIZE_MUL = {30: .45, 50: .7, 100: 1}
GOVS = ["Cairo", "Giza", "Alexandria", "Dakahlia", "Sharqia", "Gharbia", "Qalyubia", "Other"]
SESSION_DAYS = 14
attempts = {}  # ip -> [timestamps] for login rate limiting


def db():
    c = sqlite3.connect(DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c


def init():
    c = db()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT, email TEXT UNIQUE, phone TEXT, pw TEXT, is_admin INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user_id INTEGER REFERENCES users(id) ON DELETE CASCADE, exp REAL);
    CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, name TEXT, fam TEXT, price INTEGER, old INTEGER DEFAULT 0, r REAL DEFAULT 4.5,
      img TEXT, c TEXT, d TEXT, notes TEXT, stock INTEGER DEFAULT 0, is_set INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, user_id INTEGER, email TEXT, date TEXT, cust TEXT, items TEXT, sub INTEGER, disc INTEGER,
      ship INTEGER, total INTEGER, pay TEXT, status TEXT DEFAULT 'Pending', code TEXT);
    CREATE TABLE IF NOT EXISTS codes(code TEXT PRIMARY KEY, pct INTEGER, on_ INTEGER DEFAULT 1);
    CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY, pid INTEGER, n TEXT, r INTEGER, t TEXT);
    CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, n TEXT, e TEXT, m TEXT, d TEXT);
    """)
    if not c.execute("SELECT 1 FROM products").fetchone():
        for p in json.load(open(ROOT / "seed.json")):
            c.execute("INSERT INTO products VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (p["id"], p["name"], p["fam"], p["price"], p["old"], p["r"],
                      json.dumps(p["img"]), json.dumps(p["c"]), p["d"], p["notes"], p["stock"], p.get("set", 0)))
        c.execute("INSERT INTO codes VALUES('NOVA10',10,1)")
    if not c.execute("SELECT 1 FROM users WHERE is_admin=1").fetchone():
        email = os.environ.get("ADMIN_EMAIL", "admin@nova.local")
        configured_pw = os.environ.get("ADMIN_PASSWORD")
        pw = configured_pw or secrets.token_urlsafe(9)
        c.execute("INSERT INTO users(name,email,phone,pw,is_admin) VALUES('Admin',?,'',?,1)", (email, hash_pw(pw)))
        if configured_pw:
            print(f"\n  Admin account created\n  email: {email}\n  password: configured in environment\n")
        else:
            print(f"\n  Admin account created\n  email:    {email}\n  password: {pw}\n  (shown once; set ADMIN_PASSWORD on a fresh database to choose your own)\n")
    c.commit(); c.close()


def hash_pw(pw):
    salt = secrets.token_bytes(16)
    return salt.hex() + ":" + hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1).hex()


def check_pw(pw, stored):
    salt, h = stored.split(":")
    return hmac.compare_digest(hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1).hex(), h)


def prod(r):
    return dict(id=r["id"], name=r["name"], fam=r["fam"], price=r["price"], old=r["old"], r=r["r"], img=json.loads(r["img"]),
                c=json.loads(r["c"]), d=r["d"], notes=r["notes"], stock=r["stock"], set=r["is_set"])


def order(r):
    o = dict(r); o["cust"] = json.loads(o["cust"]); o["items"] = json.loads(o["items"]); return o


class Err(Exception):
    def __init__(self, code, msg): self.code, self.msg = code, msg


def need(cond, msg, code=400):
    if not cond: raise Err(code, msg)


def clean(v, n=200): return str(v or "").strip()[:n]


class H(BaseHTTPRequestHandler):
    server_version = "NOVA"

    def log_message(self, *a): pass

    def send_json(self, data, code=200):
        b = json.dumps(data).encode()
        self.send_response(code)
        for k, v in {"Content-Type": "application/json", "Content-Length": len(b), "Cache-Control": "no-store",
                     "X-Content-Type-Options": "nosniff"}.items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(b)

    def user(self, c, admin=False):
        t = self.headers.get("Authorization", "")[7:]
        r = c.execute("SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.exp>?", (t, time.time())).fetchone() if t else None
        if admin: need(r and r["is_admin"], "Admin access required", 403)
        return r

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        need(n < 100_000, "Request too large", 413)
        try: return json.loads(self.rfile.read(n) or b"{}")
        except ValueError: raise Err(400, "Invalid JSON")

    def handle_any(self, method):
        u = urlparse(self.path)
        if not u.path.startswith("/api/"):
            return self.static(u.path) if method == "GET" else self.send_json({"error": "Not found"}, 404)
        c = db()
        try:
            data = self.route(c, method, u.path[5:].strip("/"), parse_qs(u.query))
            c.commit(); self.send_json(data)
        except Err as e: c.rollback(); self.send_json({"error": e.msg}, e.code)
        except Exception as e: c.rollback(); print("ERROR", repr(e), file=sys.stderr); self.send_json({"error": "Server error"}, 500)
        finally: c.close()

    do_GET = lambda s: s.handle_any("GET")
    do_POST = lambda s: s.handle_any("POST")
    do_PUT = lambda s: s.handle_any("PUT")
    do_DELETE = lambda s: s.handle_any("DELETE")

    def static(self, p):
        f = (PUBLIC / ("index.html" if p == "/" else p.lstrip("/"))).resolve()
        if PUBLIC.resolve() not in f.parents or not f.is_file():
            return self.send_json({"error": "Not found"}, 404)
        b = f.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(f.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", len(b)); self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers(); self.wfile.write(b)

    def new_session(self, c, uid):
        t = secrets.token_urlsafe(32)
        c.execute("INSERT INTO sessions VALUES(?,?,?)", (t, uid, time.time() + SESSION_DAYS * 86400)); return t

    def route(self, c, m, path, q):
        parts, key = path.split("/"), f"{m} {path}"
        if key == "GET products":
            return {"products": [prod(r) for r in c.execute("SELECT * FROM products ORDER BY id")],
                    "reviews": [dict(r) for r in c.execute("SELECT pid,n,r,t FROM reviews ORDER BY id DESC")]}
        if key == "GET coupon":
            r = c.execute("SELECT code,pct FROM codes WHERE code=? AND on_=1", (clean(q.get("code", [""])[0]).upper(),)).fetchone()
            need(r, "That code is not valid", 404); return dict(r)
        if key in ("POST register", "POST login"):
            ip = self.client_address[0]; now = time.time()
            attempts[ip] = [t for t in attempts.get(ip, []) if now - t < 300]
            need(len(attempts[ip]) < 10, "Too many attempts, try again in a few minutes", 429)
            attempts[ip].append(now)
            b = self.body(); email = clean(b.get("email")).lower(); pw = str(b.get("password") or "")
            if path == "register":
                need(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email) and len(pw) >= 6 and clean(b.get("name")), "Enter a name, valid email and a password of 6+ characters")
                need(not c.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone(), "That email already has an account", 409)
                uid = c.execute("INSERT INTO users(name,email,phone,pw) VALUES(?,?,?,?)", (clean(b["name"]), email, clean(b.get("phone"), 30), hash_pw(pw))).lastrowid
            else:
                r = c.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
                need(r and check_pw(pw, r["pw"]), "Wrong email or password", 401); uid = r["id"]
            r = c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
            return {"token": self.new_session(c, uid), "user": dict(name=r["name"], email=r["email"], phone=r["phone"], admin=bool(r["is_admin"]))}
        if key == "POST logout":
            c.execute("DELETE FROM sessions WHERE token=?", (self.headers.get("Authorization", "")[7:],)); return {"ok": 1}
        if key in ("GET me", "PUT me"):
            u = self.user(c); need(u, "Please log in", 401)
            if m == "PUT":
                b = self.body()
                c.execute("UPDATE users SET name=?,phone=? WHERE id=?", (clean(b.get("name")) or u["name"], clean(b.get("phone"), 30), u["id"]))
                if len(str(b.get("password") or "")) >= 6: c.execute("UPDATE users SET pw=? WHERE id=?", (hash_pw(b["password"]), u["id"]))
                u = c.execute("SELECT * FROM users WHERE id=?", (u["id"],)).fetchone()
            return dict(name=u["name"], email=u["email"], phone=u["phone"], admin=bool(u["is_admin"]))
        if key == "GET my/orders":
            u = self.user(c); need(u, "Please log in", 401)
            return [order(r) for r in c.execute("SELECT * FROM orders WHERE user_id=? ORDER BY rowid DESC", (u["id"],))]
        if key == "POST orders": return self.place_order(c)
        if key == "POST reviews":
            b = self.body(); need(c.execute("SELECT 1 FROM products WHERE id=?", (b.get("pid"),)).fetchone(), "Unknown product", 404)
            need(clean(b.get("n")) and clean(b.get("t"), 1000) and b.get("r") in (1, 2, 3, 4, 5), "Add your name, rating and review")
            c.execute("INSERT INTO reviews(pid,n,r,t) VALUES(?,?,?,?)", (b["pid"], clean(b["n"], 60), b["r"], clean(b["t"], 1000)))
            avg = c.execute("SELECT AVG(r) FROM reviews WHERE pid=?", (b["pid"],)).fetchone()[0]
            c.execute("UPDATE products SET r=? WHERE id=?", (round(avg, 1), b["pid"])); return {"ok": 1}
        if key == "POST messages":
            b = self.body(); need(clean(b.get("n")) and clean(b.get("m"), 2000), "Add your name and message")
            c.execute("INSERT INTO messages(n,e,m,d) VALUES(?,?,?,?)", (clean(b["n"], 60), clean(b.get("e"), 100), clean(b["m"], 2000), str(date.today()))); return {"ok": 1}
        if parts[0] == "admin":
            self.user(c, admin=True); return self.admin(c, m, parts)
        raise Err(404, "Not found")

    def place_order(self, c):
        b, u = self.body(), self.user(c)
        cu = {k: clean(b.get("cust", {}).get(k), 300) for k in ("name", "phone", "gov", "city", "addr")}
        need(all(cu.values()) and cu["gov"] in GOVS, "Fill in all delivery details")
        items = b.get("items") or []; need(items and len(items) < 30, "Your cart is empty")
        lines, sub, need_qty = [], 0, {}
        for i in items:
            p = c.execute("SELECT * FROM products WHERE id=?", (i.get("id"),)).fetchone()
            q, s = int(i.get("q") or 0), int(i.get("s") or 100)
            need(p and 1 <= q <= 20 and s in SIZE_MUL, "Invalid item")
            price = p["price"] if p["is_set"] else round(p["price"] * SIZE_MUL[s])
            need_qty[p["id"]] = need_qty.get(p["id"], 0) + q
            need(need_qty[p["id"]] <= p["stock"], f"{p['name']} is out of stock")
            lines.append(dict(n=p["name"], s=s, q=q, p=price)); sub += price * q
        cd = c.execute("SELECT * FROM codes WHERE code=? AND on_=1", (clean(b.get("code")).upper(),)).fetchone()
        disc = round(sub * cd["pct"] / 100) if cd else 0
        ship = 0 if sub - disc >= 3000 else (50 if GOVS.index(cu["gov"]) < 3 else 80)
        oid = "N" + secrets.token_hex(3).upper()
        pay = "Card (demo, no real payment)" if "Card" in clean(b.get("pay")) else "Cash on delivery"
        c.execute("INSERT INTO orders(id,user_id,email,date,cust,items,sub,disc,ship,total,pay,code) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                  (oid, u["id"] if u else None, u["email"] if u else "", str(date.today()), json.dumps(cu), json.dumps(lines), sub, disc, ship,
                   sub - disc + ship, pay, cd["code"] if cd else None))
        for pid, q in need_qty.items(): c.execute("UPDATE products SET stock=stock-? WHERE id=?", (q, pid))
        return {"id": oid, "total": sub - disc + ship, "phone": cu["phone"], "city": cu["city"]}

    def admin(self, c, m, p):
        k = f"{m} {p[1]}"
        if k == "GET all":
            return {"orders": [order(r) for r in c.execute("SELECT * FROM orders ORDER BY rowid DESC")],
                    "products": [prod(r) for r in c.execute("SELECT * FROM products ORDER BY id")],
                    "codes": [dict(code=r["code"], pct=r["pct"], on=bool(r["on_"])) for r in c.execute("SELECT * FROM codes")],
                    "msgs": [dict(r) for r in c.execute("SELECT * FROM messages ORDER BY id DESC")]}
        b = self.body() if m in ("POST", "PUT") else {}
        if k == "POST products":
            need(clean(b.get("name")) and int(b.get("price") or 0) > 0, "Add a name and price")
            nid = c.execute("SELECT COALESCE(MAX(id),0)+1 FROM products").fetchone()[0]
            c.execute("INSERT INTO products VALUES(?,?,?,?,0,4.5,?,?,?,?,?,0)", (nid, clean(b["name"], 80), b.get("fam") if b.get("fam") in ("Woody", "Floral", "Fresh", "Oriental") else "Fresh",
                      int(b["price"]), json.dumps(["NOVA_01_Blue_Sapphire"]), json.dumps([b.get("cat", "Unisex"), "New Arrivals"]), "New NOVA fragrance.", "To be added", 20)); return {"id": nid}
        if k in ("PUT products", "DELETE products"):
            pid = int(p[2])
            if m == "DELETE": c.execute("DELETE FROM products WHERE id=?", (pid,))
            else:
                for f in ("price", "stock", "old"):
                    if f in b: c.execute(f"UPDATE products SET {f}=? WHERE id=?", (max(0, int(b[f])), pid))
                for f in ("name", "d", "notes"):
                    if f in b: c.execute(f"UPDATE products SET {f}=? WHERE id=?", (clean(b[f], 500), pid))
            return {"ok": 1}
        if k == "PUT orders":
            o = c.execute("SELECT * FROM orders WHERE id=?", (p[2],)).fetchone(); need(o, "Order not found", 404)
            st = b.get("status"); need(st in ("Pending", "Shipped", "Delivered", "Cancelled"), "Invalid status")
            if st == "Cancelled" and o["status"] != "Cancelled":  # put the stock back
                for i in json.loads(o["items"]): c.execute("UPDATE products SET stock=stock+? WHERE name=?", (i["q"], i["n"]))
            c.execute("UPDATE orders SET status=? WHERE id=?", (st, p[2])); return {"ok": 1}
        if k == "POST codes":
            need(re.match(r"^[A-Z0-9]{3,20}$", clean(b.get("code")).upper()) and 0 < int(b.get("pct") or 0) <= 90, "Code needs 3-20 letters/numbers and a percent from 1 to 90")
            c.execute("INSERT OR REPLACE INTO codes VALUES(?,?,1)", (clean(b["code"]).upper(), int(b["pct"]))); return {"ok": 1}
        if k == "PUT codes":
            c.execute("UPDATE codes SET on_=? WHERE code=?", (1 if b.get("on") else 0, p[2])); return {"ok": 1}
        raise Err(404, "Not found")


if __name__ == "__main__":
    init()
    print(f"NOVA store running at http://localhost:{PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
