import unittest
import xml.etree.ElementTree as ElementTree
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class DeploymentTemplateTests(unittest.TestCase):
    def test_launchd_template_schedules_one_shot_without_keepalive(self):
        plist = ROOT / "deploy" / "mac-mini" / "com.cosmos.ladder.maintenance.plist.example"
        root = ElementTree.parse(plist).getroot()
        dictionary = root.find("dict")
        self.assertIsNotNone(dictionary)

        children = list(dictionary)
        values = {
            children[index].text: children[index + 1]
            for index in range(0, len(children), 2)
            if children[index].tag == "key"
        }

        self.assertIn("RunAtLoad", values)
        self.assertEqual(values["StartInterval"].text, "60")
        self.assertEqual(values["ThrottleInterval"].text, "30")
        self.assertNotIn("KeepAlive", values)

    def test_systemd_timer_is_periodic_and_not_an_unbounded_loop(self):
        timer = (
            ROOT / "deploy" / "vps" / "cosmos-ladder-health.timer.example"
        ).read_text(encoding="utf-8")

        self.assertIn("OnUnitActiveSec=1min", timer)
        self.assertIn("RandomizedDelaySec=15", timer)
        self.assertIn("Persistent=true", timer)
        self.assertNotIn("Restart=always", timer)


if __name__ == "__main__":
    unittest.main()
