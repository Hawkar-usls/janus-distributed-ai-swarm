"""R1.1 isolated reference: signed manifest, persistent replicas and bounded transfer.
OpenSSL Ed25519; test keys only. No network, provider calls or live organ binding.
"""
import json
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path
from swarm_intelligence_r1 import encode, digest, state, Peer, Rowan

DOMAIN = b"JANUS-SWARM-R1.1\x00"

def openssl(*args):
    return subprocess.run(["openssl", *map(str,args)], check=True, capture_output=True).stdout

def sign(private_key, payload):
    with tempfile.TemporaryDirectory() as d:
        f = Path(d)/"payload"
        f.write_bytes(DOMAIN+payload)
        return openssl("pkeyutl","-sign","-rawin","-inkey",private_key,"-in",f)

def verify(public_key, payload, signature):
    if not isinstance(signature, bytes) or len(signature)!=64:
        return False
    try:
        with tempfile.TemporaryDirectory() as d:
            f,s = Path(d)/"payload",Path(d)/"signature"
            f.write_bytes(DOMAIN+payload)
            s.write_bytes(signature)
            openssl("pkeyutl","-verify","-rawin","-pubin","-inkey",public_key,"-in",f,"-sigfile",s)
        return True
    except (OSError,subprocess.CalledProcessError):
        return False

class Replica:
    def __init__(self,path,trust):
        self.trust = dict(trust) # operator-pinned public keys, not peer-provided
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS objects (id TEXT PRIMARY KEY, body BLOB NOT NULL, signature BLOB NOT NULL)")
        self.db.commit()
    def valid(self,key,body,sig):
        p=Peer("validator")
        if not p.receive(key,body):
            return False
        origin=json.loads(body)["origin"]
        return origin in self.trust and verify(self.trust[origin],body,sig)
    def receive(self,key,body,sig):
        if not self.valid(key,body,sig):
            return False
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO objects VALUES (?,?,?)",(key,body,sig))
            # repair damaged local bytes only with a verified object of same identity
            old=self.get(key)
            if old != (body,sig) and not self.valid(key,*old):
                self.db.execute("UPDATE objects SET body=?,signature=? WHERE id=?",(body,sig,key))
        return True
    def get(self,key):
        return self.db.execute("SELECT body,signature FROM objects WHERE id=?",(key,)).fetchone()
    def close(self):
        self.db.close()

def manifest(ids,epoch):
    return encode({"schema":"janus.swarm.manifest.r1.1","epoch":epoch,"ids":sorted(set(ids))})

def recover_signed(target, sources, body, signature, authority, expected_manifest_id, quota):
    # expected digest is pinned out of band: old signed manifests cannot silently roll back.
    if digest(body)!=expected_manifest_id or not verify(authority,body,signature):
        return {"status":"HOLD","reason":"manifest_trust"}
    try:
        obj=json.loads(body)
        ids=obj["ids"]
        if (type(obj["epoch"]) is not int or obj["epoch"]<0 or
            not isinstance(ids,list) or any(not isinstance(i,str) or len(i)!=64 or any(c not in "0123456789abcdef" for c in i) for i in ids)
            or manifest(ids,obj["epoch"])!=body):
            raise ValueError()
    except (ValueError,TypeError,KeyError,UnicodeError):
        return {"status":"HOLD","reason":"manifest_schema"}
    missing=[]
    for key in ids:
        local=target.get(key)
        if local and target.valid(key,*local):
            continue
        for src in sources:
            item=src.get(key)
            if item and quota.reserve(sum(map(len,item))) and target.receive(key,*item):
                break
        else:
            missing.append(key)
    if missing:
        return {"status":"HOLD","reason":"missing","ids":missing}
    for key in ids:
        parent=json.loads(target.get(key)[0])["parent"]
        if parent is not None and parent not in ids:
            return {"status":"HOLD","reason":"manifest_not_closed"}
    return {"status":"PASS","ids":ids}

def choose_experience(records,task):
    # deterministic, non-neural proxy; negative evidence is preserved, not converted to success
    return sorted((r for r in records if r["experience"]==task),
                  key=lambda r:(r["outcome"]!="positive",r["origin"]))

class Snap(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.keys={}
        self.trust={}
        for name in ("a","b","authority","other"):
            priv,pub=self.root/(name+".pem"),self.root/(name+".pub")
            openssl("genpkey","-algorithm","ED25519","-out",priv)
            openssl("pkey","-in",priv,"-pubout","-out",pub)
            self.keys[name],self.trust[name]=priv,pub
        self.peers=[Replica(self.root/(str(i)+".db"),{k:self.trust[k] for k in ("a","b")}) for i in range(3)]
        for p in self.peers:self.addCleanup(p.close)
        self.objects={}
        parent=None
        for origin,exp,outcome in (("a","baseline","unknown"),("b","task","negative"),("a","task","positive")):
            body=state(parent,origin,exp,outcome)
            key=digest(body)
            self.objects[key]=(body,sign(self.keys[origin],body))
            if parent is None:parent=key
        for i,(key,item) in enumerate(self.objects.items()):
            for p in (self.peers[i],self.peers[(i+1)%3]):
                self.assertTrue(p.receive(key,*item))
        self.body=manifest(self.objects,1)
        self.sig=sign(self.keys["authority"],self.body)
    def recover(self,t,sources,quota=100000,body=None,sig=None):
        return recover_signed(t,sources,self.body if body is None else body,self.sig if sig is None else sig,self.trust["authority"],digest(self.body),Rowan(quota))
    def test_partition_and_restart(self):
        t=Replica(self.root/"restart.db",self.peers[0].trust)
        self.assertEqual(self.recover(t,self.peers[:1])["status"],"HOLD")
        t.close()
        t=Replica(self.root/"restart.db",self.peers[0].trust)
        self.addCleanup(t.close)
        self.assertEqual(self.recover(t,self.peers[1:])["status"],"PASS")
        self.assertEqual({json.loads(t.get(i)[0])["outcome"] for i in self.objects},{"positive","negative","unknown"})
    def test_one_loss(self):
        for i in range(3):
            t=Replica(":memory:",self.peers[0].trust)
            self.addCleanup(t.close)
            self.assertEqual(self.recover(t,[p for j,p in enumerate(self.peers) if j!=i])["status"],"PASS")
    def test_wrong_signer_and_tamper(self):
        key,(body,sig)=next(iter(self.objects.items()))
        self.assertFalse(self.peers[0].receive(key,body,sign(self.keys["other"],body)))
        self.assertFalse(self.peers[0].receive(key,body+b" ",sig))
        self.assertFalse(self.peers[0].receive(key,body,sig[:-1]))
    def test_manifest_rollback(self):
        old=manifest([],0)
        self.assertEqual(self.recover(self.peers[0],[],body=old,sig=sign(self.keys["authority"],old))["reason"],"manifest_trust")
    def test_quota(self):
        t=Replica(":memory:",self.peers[0].trust)
        self.addCleanup(t.close)
        self.assertEqual(self.recover(t,self.peers,quota=0)["status"],"HOLD")
    def test_replay(self):
        key,(body,sig)=next(iter(self.objects.items()))
        p=self.peers[0]
        self.assertTrue(p.receive(key,body,sig))
        before=p.db.execute("SELECT count(*) FROM objects").fetchone()
        self.assertTrue(p.receive(key,body,sig))
        self.assertEqual(p.db.execute("SELECT count(*) FROM objects").fetchone(),before)
    def test_experience_proxy(self):
        rows=[json.loads(body) for body,_ in self.objects.values()]
        self.assertEqual(choose_experience(rows,"task")[0]["outcome"],"positive")
        self.assertEqual(len(choose_experience(rows,"task")),2)

if __name__=="__main__":
    unittest.main(verbosity=2)
