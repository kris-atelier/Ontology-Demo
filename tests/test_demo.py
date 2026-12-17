import copy
import unittest
from demo import Graph, evaluate, read, ROOT


class TestDemo(unittest.TestCase):
    def setUp(self):
        self.o = read(ROOT / "model/ontology.jsonld")
        self.f = read(ROOT / "data/scenarios.jsonld")
        self.p = read(ROOT / "policies/v1.json")

    def node(self, name):
        return next(n for n in self.f["@graph"] if n["@id"] == "urn:demo:" + name)

    def decide(self, name, policy=None):
        return evaluate(self.o, self.f, policy or self.p, "urn:demo:" + name)

    def test_subclass(self):
        g = Graph(self.o, self.f)
        self.assertTrue(g.is_a("urn:demo:bob", "Employee"))
        self.assertFalse(g.is_a("urn:demo:alice", "Manager"))

    def test_low(self):
        self.assertEqual(self.decide("low")["decision"], "ELIGIBLE")

    def test_policy_change(self):
        self.assertEqual(self.decide("medium")["decision"], "ELIGIBLE")
        self.assertEqual(self.decide("medium", read(ROOT / "policies/v2.json"))["decision"], "REVIEW_REQUIRED")

    def test_high(self):
        self.assertEqual(self.decide("high")["decision"], "ELIGIBLE")

    def test_boundary(self):
        self.node("low")["amount"] = 1000
        self.assertEqual(self.decide("low")["decision"], "REVIEW_REQUIRED")

    def test_blocked(self):
        self.assertEqual(self.decide("blocked-case")["decision"], "DENIED")

    def test_unknown(self):
        self.assertEqual(self.decide("unknown-case")["decision"], "REVIEW_REQUIRED")

    def test_reject(self):
        self.assertEqual(self.decide("rejected")["decision"], "DENIED")

    def test_unauthorized(self):
        self.assertEqual(self.decide("unauthorized")["decision"], "REVIEW_REQUIRED")

    def test_replay_ignored(self):
        self.node("low")["approval"] = self.node("medium")["approval"]
        self.assertEqual(self.decide("low")["decision"], "REVIEW_REQUIRED")

    def test_conflict(self):
        n = copy.deepcopy(self.node("low-m-yes"))
        n.update({"@id": "urn:demo:low-m-no", "decision": "REJECT"})
        self.f["@graph"].append(n)
        self.node("low")["approval"].append(n["@id"])
        self.assertEqual(self.decide("low")["decision"], "REVIEW_REQUIRED")

    def test_missing_data(self):
        del self.node("low")["amount"]
        self.assertEqual(self.decide("low")["decision"], "REVIEW_REQUIRED")

    def test_self_approval(self):
        self.node("low")["requester"] = "urn:demo:bob"
        self.node("bob")["manager"] = "urn:demo:bob"
        self.assertEqual(self.decide("low")["decision"], "REVIEW_REQUIRED")

    def test_wrong_relation(self):
        self.node("low")["supplier"] = "urn:demo:alice"
        with self.assertRaises(ValueError):
            self.decide("low")

    def test_duplicate_node(self):
        self.f["@graph"].append(copy.deepcopy(self.node("alice")))
        with self.assertRaises(ValueError):
            self.decide("low")

    def test_duplicate_approval(self):
        self.node("low")["approval"] *= 2
        with self.assertRaises(ValueError):
            self.decide("low")

    def test_bool_amount(self):
        self.node("low")["amount"] = True
        with self.assertRaises(ValueError):
            self.decide("low")

    def test_dangling_reference(self):
        self.node("low")["supplier"] = "urn:demo:missing"
        with self.assertRaises(ValueError):
            self.decide("low")

    def test_ontology_affects_validation(self):
        node = next(n for n in self.o["@graph"] if n["@id"].endswith("#Manager"))
        del node["parent"]
        with self.assertRaises(ValueError):
            self.decide("low")

    def test_trace_and_determinism(self):
        a = self.decide("high")
        self.assertEqual(a, self.decide("high"))
        self.assertTrue(any("FinanceReviewer" in t["outcome"] for t in a["trace"]))
        self.assertTrue(all(len(a[k]) == 64 for k in ("facts_sha256", "ontology_sha256", "policy_sha256")))
        b = self.decide("high", read(ROOT / "policies/v2.json"))
        self.assertNotEqual(a["policy_sha256"], b["policy_sha256"])
        self.assertEqual(a["facts_sha256"], b["facts_sha256"])


if __name__ == "__main__":
    unittest.main()
