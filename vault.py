"""Local-only SQLite game library and progress tracker."""
from __future__ import annotations
import argparse
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit

STATUSES = ("backlog", "playing", "completed", "paused")
STATIC = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"), "/style.css": ("style.css", "text/css; charset=utf-8")}
ROOT = Path(__file__).with_name("web")

class Invalid(ValueError):
    pass

def validate(data):
    if not isinstance(data, dict):
        raise Invalid("Expected a JSON object")
    title, platform = data.get("title"), data.get("platform")
    status, hours = data.get("status"), data.get("hours",0)
    if not isinstance(title,str) or not 1 <= len(title.strip()) <= 150:
        raise Invalid("Title must contain 1–150 characters")
    if not isinstance(platform,str) or not 1 <= len(platform.strip()) <= 60:
        raise Invalid("Platform must contain 1–60 characters")
    if status not in STATUSES:
        raise Invalid("Invalid status")
    if type(hours) not in (int,float) or not 0 <= hours <= 100000:
        raise Invalid("Hours must be between 0 and 100000")
    return title.strip(), platform.strip(), status, hours

def connect(path):
    db=sqlite3.connect(path,timeout=3)
    db.row_factory=sqlite3.Row
    return db

def init(path):
    with closing(connect(path)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS games (
          id INTEGER PRIMARY KEY,
          title TEXT NOT NULL COLLATE NOCASE, platform TEXT NOT NULL COLLATE NOCASE,
          status TEXT NOT NULL CHECK(status IN ('backlog','playing','completed','paused')),
          hours REAL NOT NULL CHECK(hours >= 0 AND hours <= 100000),
          version INTEGER NOT NULL DEFAULT 1,
          UNIQUE(title, platform))""")

def all_games(path):
    with closing(connect(path)) as db:
        return [dict(row) for row in db.execute("SELECT * FROM games ORDER BY title COLLATE NOCASE, platform COLLATE NOCASE")]

def create(path,data):
    values=validate(data)
    with closing(connect(path)) as db, db:
        cursor=db.execute("INSERT INTO games(title,platform,status,hours) VALUES(?,?,?,?)",values)
        return dict(db.execute("SELECT * FROM games WHERE id=?",(cursor.lastrowid,)).fetchone())

def update(path,game_id,data):
    values=validate(data)
    version=data.get("version")
    if type(version) is not int or version < 1:
        raise Invalid("Version required")
    with closing(connect(path)) as db, db:
        cursor=db.execute("UPDATE games SET title=?,platform=?,status=?,hours=?,version=version+1 WHERE id=? AND version=?",(*values,game_id,version))
        if not cursor.rowcount:
            return None
        return dict(db.execute("SELECT * FROM games WHERE id=?",(game_id,)).fetchone())

def remove(path,game_id,version):
    with closing(connect(path)) as db, db:
        return bool(db.execute("DELETE FROM games WHERE id=? AND version=?",(game_id,version)).rowcount)

def handler(db_path):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def send_data(self,status,data,mime="application/json; charset=utf-8"):
            body=json.dumps(data,ensure_ascii=False).encode() if mime.startswith("application/json") else data
            self.send_response(status)
            self.send_header("Content-Type",mime)
            self.send_header("Content-Length",str(len(body)))
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Security-Policy","default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
            self.end_headers()
            self.wfile.write(body)

        def allowed(self,mutating=False):
            # Restrict to local hostnames and same-origin writes (no public hosting).
            port=self.server.server_port
            hosts={f"127.0.0.1:{port}",f"localhost:{port}"}
            if self.headers.get("Host") not in hosts:
                self.send_data(403,{"error":"Local host required"})
                return False
            if mutating and self.headers.get("Origin") not in {None,*("http://"+host for host in hosts)}:
                self.send_data(403,{"error":"Same-origin writes only"})
                return False
            return True

        def payload(self):
            if self.headers.get_content_type()!="application/json":
                raise Invalid("Content-Type must be application/json")
            try:
                size=int(self.headers.get("Content-Length","0"))
                if not 1 <= size <= 16384:
                    raise Invalid("Invalid request size")
                return json.loads(self.rfile.read(size))
            except (UnicodeError,ValueError) as exc:
                raise Invalid("Invalid JSON request") from exc

        def do_GET(self):
            if not self.allowed(): return
            path=urlsplit(self.path).path
            if path=="/api/games":
                self.send_data(200,all_games(db_path))
            elif path in STATIC:
                file,mime=STATIC[path]
                self.send_data(200,(ROOT/file).read_bytes(),mime)
            else:
                self.send_data(404,{"error":"Not found"})

        def do_POST(self):
            self.write("POST")

        def do_PUT(self):
            self.write("PUT")

        def do_DELETE(self):
            self.write("DELETE")

        def write(self,method):
            if not self.allowed(True): return
            parts=urlsplit(self.path).path.strip("/").split("/")
            try:
                if method=="POST" and parts==["api","games"]:
                    self.send_data(201,create(db_path,self.payload()))
                    return
                if len(parts)!=3 or parts[:2]!=["api","games"] or not parts[2].isdigit() or len(parts[2])>18:
                    self.send_data(404,{"error":"Not found"})
                    return
                game_id=int(parts[2])
                data=self.payload()
                if method=="PUT":
                    result=update(db_path,game_id,data)
                elif method=="DELETE":
                    version=data.get("version") if isinstance(data,dict) else None
                    if type(version) is not int or version<1: raise Invalid("Version required")
                    result={"deleted":True} if remove(db_path,game_id,version) else None
                else:
                    self.send_data(405,{"error":"Method not allowed"})
                    return
                self.send_data(200 if result else 409,result or {"error":"Game changed or removed; reload and try again"})
            except Invalid as exc:
                self.send_data(400,{"error":str(exc)})
            except sqlite3.IntegrityError:
                self.send_data(409,{"error":"A game with this title and platform already exists"})
            except sqlite3.OperationalError:
                self.send_data(503,{"error":"Database busy or unavailable; retry"})

    return Handler

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,default=Path("gamevault.sqlite3"))
    p.add_argument("--port",type=int,default=8765)
    args=p.parse_args()
    init(args.db)
    with ThreadingHTTPServer(("127.0.0.1",args.port),handler(args.db)) as server:
        print(f"GameVault: http://127.0.0.1:{server.server_port}")
        try: server.serve_forever()
        except KeyboardInterrupt: pass

if __name__=="__main__":
    main()
