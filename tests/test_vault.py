from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
import unittest
from vault import init, create, all_games, update, remove, handler, Invalid

GAME={"title":"Synthetic Quest","platform":"PC","status":"backlog","hours":0}

class VaultTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/"vault.sqlite3"
        init(self.db)
    def test_lifecycle_and_optimistic_lock(self):
        item=create(self.db,GAME)
        changed=update(self.db,item["id"],{**GAME,"status":"completed","hours":14,"version":1})
        self.assertEqual(changed["version"],2)
        self.assertIsNone(update(self.db,item["id"],{**GAME,"version":1}))
        self.assertFalse(remove(self.db,item["id"],1))
        self.assertEqual(all_games(self.db)[0]["status"],"completed")
        self.assertTrue(remove(self.db,item["id"],2))
        self.assertEqual(all_games(self.db),[])
    def test_validation(self):
        with self.assertRaises(Invalid): create(self.db,{**GAME,"hours":True})
        with self.assertRaises(Invalid): create(self.db,{**GAME,"status":"unknown"})
    def test_duplicate_and_query_parameterization(self):
        import sqlite3
        create(self.db,GAME)
        with self.assertRaises(sqlite3.IntegrityError): create(self.db,{**GAME,"title":"synthetic quest"})
        create(self.db,{**GAME,"title":"O'Brien; DROP TABLE games;"})
        self.assertEqual(len(all_games(self.db)),2)
    def test_http_flow_and_cross_origin_rejection(self):
        server=ThreadingHTTPServer(("127.0.0.1",0),handler(self.db))
        thread=Thread(target=server.serve_forever,daemon=True); thread.start()
        self.addCleanup(server.server_close); self.addCleanup(thread.join,3); self.addCleanup(server.shutdown)
        c=HTTPConnection("127.0.0.1",server.server_port,timeout=3); self.addCleanup(c.close)
        def request(method,path,data=None,extra=None):
            headers={"Content-Type":"application/json",**(extra or {})}
            c.request(method,path,json.dumps(data) if data is not None else None,headers)
            r=c.getresponse();return r.status,r.read()
        self.assertEqual(request("GET","/")[0],200)
        status,body=request("POST","/api/games",GAME); self.assertEqual(status,201)
        item=json.loads(body)
        self.assertEqual(request("POST","/api/games",GAME)[0],409)
        self.assertEqual(request("POST","/api/games",{**GAME,"title":"Other"},{"Origin":"https://example.test"})[0],403)
        self.assertEqual(request("PUT",f"/api/games/{item['id']}",{**GAME,"version":1,"status":"playing"})[0],200)
        self.assertEqual(request("DELETE",f"/api/games/{item['id']}",{"version":2})[0],200)
