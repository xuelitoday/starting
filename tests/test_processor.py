import tempfile
import unittest
from pathlib import Path

from alert_agent.models import Alert
from alert_agent.processor import AlertProcessor
from alert_agent.storage import SQLiteAlertStore


class ProcessorTests(unittest.TestCase):
    def test_deduplicates_alerts_inside_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = SQLiteAlertStore(str(Path(tmp) / "alerts.db"))
            processor = AlertProcessor(
                store,
                lambda: {
                    "dedup_window_seconds": 300,
                    "receivers": [{"name": "console", "type": "console"}],
                    "default_actions": [{"type": "notify", "receiver": "console"}],
                    "rules": [],
                    "silences": []
                },
            )
            alert = Alert(
                provider="aliyun",
                source="aliyun.cloudmonitor.threshold",
                status="firing",
                severity="warning",
                title="CPU high",
                product="acs_ecs",
                resource_id="i-demo",
                metric="CPUUtilization",
            )

            first = processor.process_one(alert)
            second = processor.process_one(alert)
            stored = store.get_alert(first.alert_id)

            self.assertFalse(first.duplicate)
            self.assertTrue(second.duplicate)
            self.assertEqual(stored["occurrences"], 2)

    def test_host_inventory_is_derived_from_alerts(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = SQLiteAlertStore(str(Path(tmp) / "alerts.db"))
            alert = Alert(
                provider="aliyun",
                source="aliyun.cloudmonitor.threshold",
                status="firing",
                severity="critical",
                title="Memory high",
                product="acs_ecs",
                region="cn-hangzhou",
                resource_id="i-demo",
                resource_name="demo-ecs-01",
                metric="Host.mem.usedutilization",
            )

            store.upsert_alert(alert, dedup_window_seconds=300)
            hosts = store.list_hosts()
            stats = store.stats()

            self.assertEqual(len(hosts), 1)
            self.assertEqual(hosts[0]["display_name"], "demo-ecs-01")
            self.assertEqual(hosts[0]["state"], "critical")
            self.assertEqual(stats["hosts"], 1)


if __name__ == "__main__":
    unittest.main()
