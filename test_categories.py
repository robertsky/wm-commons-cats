from unittest.mock import patch, call
from urllib.error import HTTPError
from io import BytesIO
from categories import *
import unittest
import uuid


class Tests(unittest.TestCase):
    def test_refresh(self):
        db = HOME / (uuid.uuid4().hex + ".sqlite")
        self.addCleanup(db.unlink, missing_ok=True)
        self.addCleanup(db.with_suffix(".partial").unlink, missing_ok=True)
        try:
            graph = {ROOT:[("Category:Bedok",False),("Category:Jurong",False)],"Category:Bedok":[("Category:Jurong",False)],"Category:Jurong":[(ROOT,False)]}
            build(db, graph.get, True)
            self.assertIsNone(completed(db))
            ensure(db, fetch=graph.get)
            stamp = completed(db)
            ensure(db, fetch=lambda t: self.fail())
            with self.assertRaises(OSError):
                ensure(db, True, lambda t: graph[t] if t == ROOT else self.fail_network())
            self.assertEqual(completed(db), stamp)
            con = sqlite3.connect(db)
            self.assertEqual(con.execute("SELECT count(*) FROM edges").fetchone()[0], 4)
            con.execute("UPDATE metadata SET completed=completed-86401")
            con.commit()
            con.close()
            ensure(db, fetch=lambda t: self.fail() if t == ROOT else graph[t])
            self.assertGreater(completed(db), time.time()-60)

        finally:
            pass

    def fail_network(self):
        raise OSError()


class ScopeTests(unittest.TestCase):
    def test_boundary_and_cycles(self):
        db = HOME / (uuid.uuid4().hex + ".sqlite")
        self.addCleanup(db.unlink, missing_ok=True)
        calls = []
        def fetch(title):
            self.assertNotIn(title, calls)
            calls.append(title)
            return [(x, False) for x in [ROOT, "Category:Bedok", "Category:Malaysia",
                     "Category:Singapore School Manila", "Category:Singaporeans in Japan",
                     "Category:Asia", "Category:History of the Straits Settlements"]]
        build(db, fetch)
        self.assertEqual(calls, [ROOT, "Category:Bedok"])
        con = sqlite3.connect(db)
        self.assertEqual(con.execute("SELECT count(*) FROM skipped").fetchone()[0], 10)
        con.close()

class RequestTests(unittest.TestCase):
    @staticmethod
    def limited(value):
        return HTTPError("https://commons.wikimedia.org/", 429, "Limited",
                         {"Retry-After": value} if value else {}, None)

    @patch("categories.time.sleep")
    @patch("categories.urlopen")
    def test_retry(self, request, sleep):
        request.side_effect = [self.limited("90"), BytesIO(b'{"query":{"pages":[]}}')]
        self.assertEqual(list(children(ROOT)), [])
        self.assertEqual(sleep.call_args_list, [call(.5), call(90), call(.5)])
        for args in request.call_args_list:
            self.assertEqual(args.args[0].get_header("User-agent"),
                             "Singapore categorisation tool. Run by User:Robertsky. Email: contact@robertsky.com")

    @patch("categories.time.time", return_value=0)
    def test_http_date(self, clock):
        with self.limited("Thu, 01 Jan 1970 00:02:00 GMT") as error:
            self.assertEqual(retry_delay(error, 0), 120)

    @patch("categories.time.sleep")
    @patch("categories.urlopen")
    def test_stop(self, request, sleep):
        request.side_effect = [self.limited(v) for v in ["", "invalid", "", "", ""]]
        with self.assertRaises(HTTPError):
            list(children(ROOT))
        self.assertEqual(request.call_count, 5)
        self.assertEqual(sleep.call_args_list[1::2], [call(60), call(120), call(240), call(480)])


if __name__ == "__main__":
    unittest.main()
