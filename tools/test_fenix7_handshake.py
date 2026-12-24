"""Regression guards for the handshake changes made while testing on a physical fenix 7.

These are source-level checks. They do not prove that a sensor accepts the handshake.
"""
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "source" / "ScoutApp.mc").read_text(encoding="utf-8")
MATH = (ROOT / "source" / "KeksP256.mc").read_text(encoding="utf-8")
TASKS = (ROOT / "source" / "KeksTasks.mc").read_text(encoding="utf-8")


def constant(name):
    return int(re.search(r"static const %s = (\d+);" % name, APP).group(1))


def method(name, end_marker):
    start = APP.index(name)
    return APP[start:APP.index(end_marker, start)]


class Fenix7HandshakeTests(unittest.TestCase):
    SENSOR_IDLE_LIMIT_MS = 3200

    def test_stall_stays_below_the_sensor_idle_limit(self):
        self.assertLess(constant("STALL_MS") + constant("KEEPALIVE_TIMEOUT_MS"), self.SENSOR_IDLE_LIMIT_MS)
        self.assertLess(constant("STALL_READ_MS"), constant("STALL_MS"))

    def test_commands_wait_after_an_auth_indication(self):
        send = method("    function send() {", "    function onWriteComplete(status, isExtra)")
        self.assertLess(send.index("sinceInd < AUTH_GAP_MS"), send.index("characteristic.requestWrite(command,"))
        self.assertIn("if (isAuth) { ScoutKeksWriteScheduler.lastAuthIndMs = System.getTimer(); }", APP)

    def test_missing_05_continues_inside_the_idle_limit(self):
        self.assertLess(constant("AUTH_GAP_MS") + constant("NO05_MS"), self.SENSOR_IDLE_LIMIT_MS)
        body = method("static function continueWithout05()", "static function bondStep()")
        self.assertIn('!freshKeksState.equals("WAIT_AUTH_STATUS")', body)
        self.assertIn("queueCertificateRequest(0, freshKeksPartA);", body)

    def test_a_late_negative_05_still_aborts(self):
        late = APP.split("if (opcode == 0x05 && continuedWithout05) {", 1)[1].split("return;", 1)[0]
        self.assertIn('abortFreshKeks("sensor-authentication-rejected")', late)

    def test_one_rejected_authentication_stops_the_attempts(self):
        self.assertEqual(constant("MAX_AUTH_REJECTS"), 1)
        self.assertIn("if (authStopped()) {", APP)

    def test_both_bond_endings(self):
        self.assertIn("var wantsBondRequest = value.size() == 2 && bytesEqual(value, [0x06,0x00]b);", APP)
        self.assertIn("bytesEqual(value, [0x06,0x01]b)", APP)
        self.assertIn('queueKeks(null, [0x07]b, "BOND_REQUEST");', APP)

    def test_signature_pair_is_used_once(self):
        use = APP.index("var nonce = preparedNonce;")
        self.assertLess(APP.index("preparedNonce = null;", use), APP.index("new KeksNonceSignTask(", use))

    def test_unrolled_math_is_checked_on_the_watch(self):
        self.assertIn("fast = ok;", MATH)
        self.assertIn("KeksP256.checkFast()", APP)
        self.assertIn("return fast ? fMul(a, b) : montMul(a, b, FIELD_P, 1l);", MATH)
        self.assertIn('"006-B3906-00"', TASKS)


if __name__ == "__main__":
    unittest.main()
