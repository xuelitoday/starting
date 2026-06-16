import json
import unittest
from pathlib import Path

from alert_agent.parsers import parse_aliyun_request, parse_json_payload

ROOT = Path(__file__).resolve().parent.parent


class ParserTests(unittest.TestCase):
    def test_cloudmonitor_threshold_form(self):
        body = (ROOT / "samples" / "cloudmonitor_threshold.form").read_bytes()
        alerts = parse_aliyun_request("application/x-www-form-urlencoded", body)

        self.assertEqual(len(alerts), 1)
        alert = alerts[0]
        self.assertEqual(alert.source, "aliyun.cloudmonitor.threshold")
        self.assertEqual(alert.status, "firing")
        self.assertEqual(alert.severity, "warning")
        self.assertEqual(alert.product, "acs_ecs")
        self.assertEqual(alert.region, "cn-hangzhou")
        self.assertEqual(alert.resource_id, "i-demo123")

    def test_cloudmonitor_event_json(self):
        payload = json.loads((ROOT / "samples" / "cloudmonitor_event.json").read_text(encoding="utf-8"))
        alert = parse_json_payload(payload, source_hint="cloudmonitor_event")[0]

        self.assertEqual(alert.source, "aliyun.cloudmonitor.event")
        self.assertEqual(alert.product, "ECS")
        self.assertEqual(alert.status, "firing")
        self.assertEqual(alert.resource_id, "acs:ecs:cn-hangzhou:1234567890123456:instance/i-demo123")

    def test_sls_eventbridge(self):
        payload = json.loads((ROOT / "samples" / "sls_eventbridge.json").read_text(encoding="utf-8"))
        alert = parse_json_payload(payload, source_hint="sls")[0]

        self.assertEqual(alert.source, "acs.sls.alert")
        self.assertEqual(alert.status, "firing")
        self.assertEqual(alert.severity, "critical")
        self.assertEqual(alert.product, "sls")
        self.assertEqual(alert.resource_id, "prod-logs/nginx")


if __name__ == "__main__":
    unittest.main()
