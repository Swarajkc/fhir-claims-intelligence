"""Additional Spark tests. Set RUN_SPARK_TESTS=1 once the JVM and PySpark are available."""
import os
import unittest


@unittest.skipUnless(os.environ.get("RUN_SPARK_TESTS") == "1", "Requires the optional local Spark test run")
class SparkRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pyspark.sql import SparkSession
        os.environ["SPARK_LOCAL_IP"] = "127.0.0.1"
        cls.s = (SparkSession.builder.master("local[2]").appName("Silver expressions")
                 .config("spark.ui.enabled", "false").config("spark.sql.session.timeZone", "UTC")
                 .config("spark.sql.shuffle.partitions", 2).getOrCreate())
        cls.s.sparkContext.setLogLevel("ERROR")

    @classmethod
    def tearDownClass(cls):
        cls.s.stop()

    def test_references(self):
        from payer.parse import normalize, state
        x = self.s.sql("""
          SELECT id,named_struct('reference',ref,'identifier',null,'display',null) AS p FROM VALUES
          (1,'Patient/p1'),(2,'https://hapi.fhir.org/baseR4/Patient/p1'),(3,'https://other/Patient/p1'),
          (4,'Patient/p1/_history/1'),(5,'Organization/p1') AS t(id,ref)
        """)
        v = normalize("p", "Patient")
        rows = x.orderBy("id").select(v, state("p", v)).take(5)
        self.assertEqual([r[0] for r in rows], ["Patient/p1", "Patient/p1", None, None, None])
        self.assertEqual(rows[3][1], "VERSION_UNVERIFIED")

    def test_precision_currency_and_zero(self):
        from payer.parse import valid_money
        x = self.s.sql("""
          SELECT id, named_struct('value',val,'currency',cur) AS m FROM VALUES
            (1,'70.125','USD'),(2,'0.00','USD'),(3,'-2','USD'),(4,'5','XYZ'),(5,'0.12345678901234567','USD'),
            (6,'abc','USD'),(7,null,'USD') AS t(id,val,cur)
        """)
        a = [r[0] for r in x.orderBy("id").select(valid_money("m")).take(7)]
        self.assertEqual(str(a[0]), "70.1250000000000000")
        self.assertEqual(a[1], 0)
        self.assertEqual(a[2:], [None] * 5)

    def test_date_precision(self):
        from payer.parse import invalid_date, month, cal_day
        x = self.s.sql("""SELECT * FROM VALUES (1,'2024-02-29'),(2,'2025-02-29'),(3,'2025-02'),
                       (4,'2025-01-31T23:59:59-05:00'),(5,'2025-13') AS t(id,d)""")
        a = x.orderBy("id").select(invalid_date("d"), month("d",cal_day("d"))).take(5)
        self.assertEqual([r[0] for r in a], [False, True, False, False, True])
        self.assertEqual([r[1] for r in a], ["2024-02", "UNKNOWN", "2025-02", "2025-01", "UNKNOWN"])

    def test_opaque_version_tie_and_latest(self):
        from payer.parse import current
        x = self.s.sql("""
          SELECT 'local' source_system, 'Patient' resource_type,id resource_id,b bronze_key,
                 'batch' batch_id,cast(ts as timestamp) source_updated_at,'match' search_mode,
                 '{"active":true}' raw_json
          FROM VALUES ('p','b1','2025-01-02'),('p','b2','2025-01-01'),
                      ('q','b3','2025-01-01'),('q','b4','2025-01-01') AS v(id,b,ts)
        """)
        a = current(x, "Patient", "s").orderBy("resource_id").select("bronze_key","errors").take(2)
        self.assertEqual(a[0][0], "b1")
        self.assertIn("AMBIGUOUS_VERSION", a[1][1])
