import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from alerts import ALERTS, CRITICAL, INFO, RECOVERY, STATUS, WARNING, AlertEngine, to_float  # noqa: E402

T0 = 1_800_000_000.0


def state(temp=21, ldr=89, distance=100.0, is_safe=True, url="https://a.trycloudflare.com", ts01=None, ts02=None):
    node01 = {"hum": 48, "ldr_percent": ldr, "ldr_raw": 3644, "pir": 0, "temp": temp}
    node02 = {"distance_cm": distance, "is_safe": is_safe}
    if ts01 is not None:
        node01["ts"] = ts01
    if ts02 is not None:
        node02["ts"] = ts02
    return {"Node_01": node01, "Node_02": node02}, {"streamUrl": url}


def keys(alerts):
    return [(a.key, a.level) for a in alerts]


class StartupTest(unittest.TestCase):
    def test_normal_state_sends_nothing(self):
        engine = AlertEngine()
        for i in range(20):
            self.assertEqual(engine.on_snapshot(T0 + i * 2, *state()), [])

    def test_report_sample_data_alerts_on_proximity_only(self):
        engine = AlertEngine()
        alerts = engine.on_snapshot(T0, {
            "Node_01": {"hum": 48, "ldr_percent": 89, "ldr_raw": 3644, "pir": 1, "temp": 21},
            "Node_02": {"distance_cm": 7.4, "is_safe": False},
        }, {"streamUrl": "https://x.trycloudflare.com"})
        self.assertEqual(keys(alerts), [("proximity", CRITICAL)])
        self.assertEqual(alerts[0].channel, ALERTS)
        self.assertTrue(alerts[0].mention)
        self.assertEqual(alerts[0].fields["ระยะที่วัดได้"], "7.4 ซม.")
        self.assertEqual(alerts[0].fields["is_safe"], "false")

    def test_empty_or_missing_data_is_ignored(self):
        engine = AlertEngine()
        self.assertEqual(engine.on_snapshot(T0, None, None), [])
        self.assertEqual(engine.on_snapshot(T0 + 2, {"Node_01": "bad"}, []), [])
        self.assertEqual(engine.on_snapshot(T0 + 4, {"Node_01": {"temp": None}, "Node_02": {}}, {}), [])


class ProximityTest(unittest.TestCase):
    def test_threshold_is_30_cm(self):
        engine = AlertEngine()
        self.assertEqual(engine.on_snapshot(T0, *state(distance=30.0)), [])
        self.assertEqual(keys(engine.on_snapshot(T0 + 2, *state(distance=29.9))), [("proximity", CRITICAL)])

    def test_fires_once_repeats_after_5_minutes_and_recovers(self):
        engine = AlertEngine()
        self.assertEqual(len(engine.on_snapshot(T0, *state(distance=10))), 1)
        for t in range(2, 300, 2):
            self.assertEqual(engine.on_snapshot(T0 + t, *state(distance=10)), [], t)
        repeat = engine.on_snapshot(T0 + 300, *state(distance=10))
        self.assertEqual(keys(repeat), [("proximity", CRITICAL)])
        self.assertFalse(repeat[0].mention)
        self.assertEqual(engine.on_snapshot(T0 + 302, *state(distance=80)), [])
        self.assertEqual(engine.on_snapshot(T0 + 310, *state(distance=80)), [])
        self.assertEqual(keys(engine.on_snapshot(T0 + 312, *state(distance=80))), [("proximity", RECOVERY)])
        self.assertEqual(engine.on_snapshot(T0 + 314, *state(distance=80)), [])

    def test_brief_clear_does_not_recover(self):
        engine = AlertEngine()
        engine.on_snapshot(T0, *state(distance=10))
        engine.on_snapshot(T0 + 2, *state(distance=80))
        engine.on_snapshot(T0 + 4, *state(distance=10))
        self.assertEqual(engine.on_snapshot(T0 + 13, *state(distance=80)), [])
        self.assertEqual(engine.on_snapshot(T0 + 20, *state(distance=80)), [])
        self.assertEqual(keys(engine.on_snapshot(T0 + 23, *state(distance=80))), [("proximity", RECOVERY)])

    def test_missing_distance_keeps_state(self):
        engine = AlertEngine()
        engine.on_snapshot(T0, *state(distance=10))
        for t in range(2, 40, 2):
            self.assertEqual(engine.on_snapshot(T0 + t, *state(distance=None)), [])
        self.assertIn("มีวัตถุเข้าใกล้เครื่อง", engine.active_alerts())


class TemperatureTest(unittest.TestCase):
    def test_threshold_is_45_c(self):
        engine = AlertEngine()
        self.assertEqual(engine.on_snapshot(T0, *state(temp=44.9)), [])
        alerts = engine.on_snapshot(T0 + 2, *state(temp=45))
        self.assertEqual(keys(alerts), [("temperature", CRITICAL)])
        self.assertEqual(alerts[0].fields["อุณหภูมิ"], "45 °C")

    def test_hysteresis_and_recovery(self):
        engine = AlertEngine()
        engine.on_snapshot(T0, *state(temp=46))
        for t in range(2, 200, 2):
            self.assertEqual(engine.on_snapshot(T0 + t, *state(temp=44)), [], t)
        self.assertEqual(engine.on_snapshot(T0 + 200, *state(temp=40)), [])
        self.assertEqual(keys(engine.on_snapshot(T0 + 260, *state(temp=40))), [("temperature", RECOVERY)])

    def test_repeat_only_while_over_limit(self):
        engine = AlertEngine()
        engine.on_snapshot(T0, *state(temp=46))
        self.assertEqual(engine.on_snapshot(T0 + 700, *state(temp=44)), [])
        self.assertEqual(keys(engine.on_snapshot(T0 + 702, *state(temp=46))), [("temperature", CRITICAL)])


class DaylightTest(unittest.TestCase):
    def test_no_message_on_start(self):
        engine = AlertEngine()
        self.assertEqual(engine.on_snapshot(T0, *state(ldr=10)), [])
        self.assertEqual(engine.daylight, "night")

    def test_morning_after_stable_period(self):
        engine = AlertEngine()
        engine.on_snapshot(T0, *state(ldr=10))
        for t in range(2, 122, 2):
            self.assertEqual(engine.on_snapshot(T0 + t, *state(ldr=35)), [], t)
        alerts = engine.on_snapshot(T0 + 122, *state(ldr=35))
        self.assertEqual(keys(alerts), [("daylight", INFO)])
        self.assertEqual(alerts[0].channel, STATUS)
        self.assertEqual(engine.daylight, "day")

    def test_flicker_around_threshold_is_silent(self):
        engine = AlertEngine()
        engine.on_snapshot(T0, *state(ldr=50))
        values = [29, 31, 28, 30, 29.5, 27.5, 31, 29]
        for i, v in enumerate(values * 10):
            self.assertEqual(engine.on_snapshot(T0 + 2 + i * 2, *state(ldr=v)), [])
        self.assertEqual(engine.daylight, "day")

    def test_short_shadow_is_silent(self):
        engine = AlertEngine()
        engine.on_snapshot(T0, *state(ldr=50))
        for t in range(2, 60, 2):
            self.assertEqual(engine.on_snapshot(T0 + t, *state(ldr=5)), [])
        for t in range(60, 400, 2):
            self.assertEqual(engine.on_snapshot(T0 + t, *state(ldr=50)), [])

    def test_cooldown_per_direction(self):
        engine = AlertEngine()
        engine.on_snapshot(T0, *state(ldr=50))
        t = T0

        def hold(value, seconds):
            nonlocal t
            out = []
            for _ in range(int(seconds / 2)):
                t += 2
                out += engine.on_snapshot(t, *state(ldr=value))
            return out

        self.assertEqual(keys(hold(5, 130)), [("daylight", INFO)])
        self.assertEqual(keys(hold(50, 130)), [("daylight", INFO)])
        self.assertEqual(hold(5, 130), [])
        self.assertEqual(engine.daylight, "night")
        t += 3 * 3600
        self.assertEqual(keys(hold(50, 130)), [("daylight", INFO)])


class StreamTest(unittest.TestCase):
    def test_url_change(self):
        engine = AlertEngine()
        self.assertEqual(engine.on_snapshot(T0, *state(url="https://a.trycloudflare.com")), [])
        self.assertEqual(engine.on_snapshot(T0 + 2, *state(url="https://a.trycloudflare.com")), [])
        alerts = engine.on_snapshot(T0 + 4, *state(url="https://b.trycloudflare.com"))
        self.assertEqual(keys(alerts), [("stream_url", WARNING)])
        self.assertEqual(alerts[0].fields["ลิงก์ใหม่"], "https://b.trycloudflare.com")
        self.assertEqual(engine.on_snapshot(T0 + 6, *state(url="")), [])
        self.assertEqual(engine.stream_url, "https://b.trycloudflare.com")

    def test_reachability_needs_two_failures(self):
        engine = AlertEngine()
        url = "https://a.trycloudflare.com"
        engine.on_snapshot(T0, *state(url=url))
        self.assertEqual(engine.on_stream_check(T0 + 60, url, False, "HTTP 530"), [])
        self.assertEqual(engine.on_stream_check(T0 + 120, url, True, "HTTP 200"), [])
        self.assertEqual(engine.on_stream_check(T0 + 180, url, False, "HTTP 530"), [])
        self.assertEqual(keys(engine.on_stream_check(T0 + 240, url, False, "HTTP 530")),
                         [("stream_down", WARNING)])
        self.assertEqual(engine.on_stream_check(T0 + 300, url, False, "HTTP 530"), [])
        self.assertEqual(keys(engine.on_stream_check(T0 + 360, url, True, "HTTP 200")),
                         [("stream_down", RECOVERY)])

    def test_new_url_resets_stream_alert(self):
        engine = AlertEngine()
        engine.on_snapshot(T0, *state(url="https://a.x"))
        engine.on_stream_check(T0 + 60, "https://a.x", False, "x")
        engine.on_stream_check(T0 + 120, "https://a.x", False, "x")
        engine.on_snapshot(T0 + 130, *state(url="https://b.x"))
        self.assertNotIn("เปิดภาพสดไม่ได้", engine.active_alerts())
        self.assertEqual(engine.on_stream_check(T0 + 140, "https://a.x", False, "x"), [])


class StaleTest(unittest.TestCase):
    def test_node01_heartbeat(self):
        engine = AlertEngine()
        ts = (T0 - 1) * 1000
        self.assertEqual(engine.on_snapshot(T0, *state(ts01=ts)), [])
        self.assertEqual(engine.on_snapshot(T0 + 14, *state(ts01=ts)), [])
        alerts = engine.on_snapshot(T0 + 17, *state(ts01=ts))
        self.assertEqual(keys(alerts), [("stale_Node_01", CRITICAL)])
        self.assertEqual(alerts[0].channel, ALERTS)
        self.assertEqual(engine.on_snapshot(T0 + 30, *state(ts01=ts)), [])
        self.assertEqual(keys(engine.on_snapshot(T0 + 32, *state(ts01=(T0 + 31) * 1000))),
                         [("stale_Node_01", RECOVERY)])

    def test_node02_heartbeat_is_warning(self):
        engine = AlertEngine()
        alerts = engine.on_snapshot(T0, *state(ts02=(T0 - 31) * 1000))
        self.assertEqual(keys(alerts), [("stale_Node_02", WARNING)])
        self.assertEqual(alerts[0].channel, STATUS)

    def test_without_ts_no_heartbeat_check(self):
        engine = AlertEngine()
        for t in range(0, 600, 2):
            self.assertEqual(engine.on_snapshot(T0 + t, *state()), [])


class FirebaseDownTest(unittest.TestCase):
    def test_alert_after_30_seconds_and_recover(self):
        engine = AlertEngine()
        engine.on_snapshot(T0, *state())
        for t in range(2, 32, 2):
            self.assertEqual(engine.on_fetch_failed(T0 + t, "timeout"), [], t)
        self.assertEqual(keys(engine.on_fetch_failed(T0 + 32, "timeout")), [("firebase_down", WARNING)])
        self.assertEqual(engine.on_fetch_failed(T0 + 34, "timeout"), [])
        self.assertEqual(keys(engine.on_snapshot(T0 + 36, *state())), [("firebase_down", RECOVERY)])

    def test_short_outage_is_silent(self):
        engine = AlertEngine()
        for cycle in range(5):
            base = T0 + cycle * 100
            for t in range(0, 20, 2):
                self.assertEqual(engine.on_fetch_failed(base + t, "x"), [])
            self.assertEqual(engine.on_snapshot(base + 20, *state()), [])


def real_state(distance=-1.0, is_safe=True, uptime=3856, temp=31.4, ldr=0):
    live = {
        "Node_01": {"hum": 67.2, "ldr_percent": ldr, "ldr_raw": 0, "pir": 1, "temp": temp},
        "Node_02": {
            "decision": {"is_safe": is_safe, "reason": "READY_TO_ACTIVATE", "safety_status": "BLOCKED",
                         "should_work": True},
            "sensors": {"distance_cm": distance,
                        "ina219": {"bus_voltage_v": 0.0, "current_ma": 0.2, "power_mw": 0.0}},
            "turret": {"laser_on": False, "pan_deg": 75.0, "state": "SAFETY_BLOCK", "tilt_deg": 0.0},
            "uptime_sec": uptime,
        },
    }
    return live, {"streamUrl": "https://final-challenged-muscle-apache.trycloudflare.com"}


class RealSchemaTest(unittest.TestCase):
    def test_current_firebase_data_sends_nothing_at_start(self):
        engine = AlertEngine()
        self.assertEqual(engine.on_snapshot(T0, *real_state()), [])

    def test_negative_distance_is_no_data(self):
        engine = AlertEngine()
        for t in range(0, 20, 2):
            self.assertEqual(engine.on_snapshot(T0 + t, *real_state(distance=-1.0, uptime=100 + t)), [])
        self.assertNotIn("มีวัตถุเข้าใกล้เครื่อง", engine.active_alerts())

    def test_nested_distance_and_is_safe(self):
        engine = AlertEngine()
        alerts = engine.on_snapshot(T0, *real_state(distance=12.5, is_safe=False))
        self.assertEqual(keys(alerts), [("proximity", CRITICAL)])
        self.assertEqual(alerts[0].fields["ระยะที่วัดได้"], "12.5 ซม.")
        self.assertEqual(alerts[0].fields["is_safe"], "false")

    def test_frozen_uptime_means_gateway_offline(self):
        engine = AlertEngine()
        for t in range(0, 32, 2):
            self.assertEqual(engine.on_snapshot(T0 + t, *real_state(uptime=3856)), [], t)
        alerts = engine.on_snapshot(T0 + 32, *real_state(uptime=3856))
        self.assertEqual(keys(alerts), [("stale_Node_02", WARNING)])
        self.assertEqual(alerts[0].channel, STATUS)
        self.assertEqual(engine.on_snapshot(T0 + 34, *real_state(uptime=3856)), [])
        self.assertEqual(keys(engine.on_snapshot(T0 + 36, *real_state(uptime=3900))),
                         [("stale_Node_02", RECOVERY)])

    def test_increasing_uptime_is_healthy(self):
        engine = AlertEngine()
        for t in range(0, 300, 2):
            self.assertEqual(engine.on_snapshot(T0 + t, *real_state(uptime=1000 + t)), [], t)

    def test_uptime_drop_means_reboot(self):
        engine = AlertEngine()
        engine.on_snapshot(T0, *real_state(uptime=3856))
        alerts = engine.on_snapshot(T0 + 2, *real_state(uptime=4))
        self.assertEqual(keys(alerts), [("node02_reboot", WARNING)])
        self.assertEqual(alerts[0].fields["uptime ใหม่"], "4 วินาที")


class ToFloatTest(unittest.TestCase):
    def test_values(self):
        self.assertEqual(to_float(7.4), 7.4)
        self.assertEqual(to_float("21"), 21.0)
        self.assertIsNone(to_float(None))
        self.assertIsNone(to_float(True))
        self.assertIsNone(to_float("abc"))
        self.assertIsNone(to_float(float("nan")))
        self.assertIsNone(to_float({"a": 1}))


if __name__ == "__main__":
    unittest.main()
