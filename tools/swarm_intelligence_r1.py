"""SWARM R1: isolated in-memory reference experiment; no network or external effects."""
import hashlib
import itertools
import json
import unittest

def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")

def digest(data):
    return hashlib.sha256(data).hexdigest()

def state(parent, origin, experience, outcome):
    return encode({"schema": "janus.swarm.state.r1", "parent": parent,
                   "origin": origin, "experience": experience, "outcome": outcome})

class Peer:
    def __init__(self, name):
        self.name = name
        self.objects = {}

    def receive(self, expected, payload):
        if not isinstance(payload, bytes) or digest(payload) != expected:
            return False
        try:
            obj = json.loads(payload)
            if (not isinstance(obj, dict) or set(obj) != {"schema","parent","origin","experience","outcome"}
                or obj["schema"] != "janus.swarm.state.r1"
                or obj["outcome"] not in ("positive","negative","unknown")
                or not isinstance(obj["origin"], str) or not isinstance(obj["experience"], str)
                or (obj["parent"] is not None and
                    (not isinstance(obj["parent"], str) or len(obj["parent"]) != 64
                     or any(c not in "0123456789abcdef" for c in obj["parent"])))
                or encode(obj) != payload):
                return False
        except (ValueError, TypeError, UnicodeError):
            return False
        self.objects[expected] = payload
        return True

    def record(self, parent, experience, outcome):
        payload = state(parent, self.name, experience, outcome)
        key = digest(payload)
        if parent is not None and parent not in self.objects:
            raise ValueError("missing local parent")
        if not self.receive(key, payload):
            raise ValueError("invalid state")
        return key

class Rowan:
    def __init__(self, byte_budget):
        self.remaining = byte_budget

    def reserve(self, size, paid=False):
        if paid or size < 0 or size > self.remaining:
            return False
        self.remaining -= size
        return True

def recover(target, peers, expected_ids, rowan):
    """Trusted manifest IDs required; peer content is untrusted, never executed."""
    for key in sorted(set(expected_ids)):
        if key in target.objects and target.receive(key, target.objects[key]):
            continue
        target.objects.pop(key, None)
        for peer in peers:
            payload = peer.objects.get(key)
            if not isinstance(payload, bytes):
                continue
            if not rowan.reserve(len(payload)):
                continue
            if target.receive(key, payload):
                break
    missing = sorted(set(expected_ids) - set(target.objects))
    dangling = sorted(key for key in set(expected_ids) & set(target.objects)
                      if (parent := json.loads(target.objects[key])["parent"]) is not None
                      and parent not in target.objects)
    return {"status": "PASS" if not missing and not dangling else "HOLD",
            "missing": missing, "dangling": dangling}

class Snap(unittest.TestCase):
    def setUp(self):
        self.peers = [Peer(str(i)) for i in range(4)]
        a, b, c, d = self.peers
        root = a.record(None, "baseline", "unknown")
        for p in (b,c,d):
            p.receive(root,a.objects[root])
        left = b.record(root, "failed path", "negative")
        right = c.record(root, "candidate", "positive")
        a.receive(left,b.objects[left])
        d.receive(left,b.objects[left])
        b.receive(right,c.objects[right])
        d.receive(right,c.objects[right])
        self.ids = {root,left,right}

    def test_all_single_and_double_losses(self):
        for n in (1,2):
            for lost in itertools.combinations(range(4),n):
                with self.subTest(lost=lost):
                    peers = [p for i,p in enumerate(self.peers) if i not in lost]
                    new = Peer("replacement")
                    self.assertEqual(recover(new,peers,self.ids,Rowan(100000))["status"],"PASS")
                    self.assertEqual(set(new.objects),self.ids)
                    self.assertEqual({json.loads(v)["outcome"] for v in new.objects.values()},
                                     {"negative","positive","unknown"})

    def test_corrupt_peer_then_valid_peer(self):
        bad = Peer("bad")
        bad.objects = {key:b"corrupt" for key in self.ids}
        new = Peer("replacement")
        self.assertEqual(recover(new,[bad]+self.peers,self.ids,Rowan(100000))["status"],"PASS")

    def test_all_lost(self):
        self.assertEqual(recover(Peer("new"),[],self.ids,Rowan(100000))["status"],"HOLD")

    def test_replay(self):
        p = Peer("new")
        key,payload = next(iter(self.peers[0].objects.items()))
        self.assertTrue(p.receive(key,payload))
        self.assertTrue(p.receive(key,payload))
        self.assertEqual(len(p.objects),1)

    def test_paid_and_exhaustion(self):
        quota = Rowan(0)
        self.assertFalse(quota.reserve(0,paid=True))
        self.assertEqual(recover(Peer("new"),self.peers,self.ids,quota)["status"],"HOLD")

    def test_missing_parent(self):
        p = Peer("new")
        child = state("a"*64,"peer","orphan","negative")
        key = digest(child)
        p.receive(key,child)
        self.assertEqual(recover(p,[],{key},Rowan(0))["status"],"HOLD")

    def test_digest_not_trust(self):
        p = Peer("new")
        fake = state(None,"claimed-origin","unverified assertion","positive")
        self.assertTrue(p.receive(digest(fake),fake))
        self.assertNotIn(digest(fake),self.ids)

if __name__ == "__main__":
    unittest.main(verbosity=2)
