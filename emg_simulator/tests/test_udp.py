"""
Automated Unit Tests for the EMG UDP Transmitter Module.
Verifies JSON schema conformity, non-blocking socket execution without a receiver,
port 5006 configuration, and clean start/stop lifecycle.
"""

import json
import os
import socket
import sys
import time
import unittest

# Ensure emg_simulator package path is present
pkg_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if pkg_dir not in sys.path:
    sys.path.insert(0, pkg_dir)

from config import UDP_HOST, UDP_PORT
from data_models import ChannelFeatures, EMGPacket
from udp_sender import UDPSender


class TestEMGUDP(unittest.TestCase):
    """Test suite for UDPSender and EMGPacket schema."""

    def test_packet_json_schema_conformity(self) -> None:
        """9. Verify the UDP packet is valid JSON and follows the documented contract."""
        dummy_features = {
            "forearm_flexor": ChannelFeatures(
                raw=12.4, filtered=11.2, rectified=11.2, envelope=8.5, rms=14.2, mav=10.1, activation=0.25
            ),
            "forearm_extensor": ChannelFeatures(
                raw=3.1, filtered=2.9, rectified=2.9, envelope=2.1, rms=3.8, mav=2.4, activation=0.06
            ),
        }

        packet = EMGPacket.create_live(
            features=dummy_features,
            scenario="LIGHT CONTRACTION",
            sample_rate_hz=1000,
            signal_valid=True,
        )

        json_str = packet.to_json()
        parsed = json.loads(json_str)

        # Schema Validation (Schema Version 2)
        self.assertEqual(parsed["schema_version"], 2)
        self.assertEqual(parsed["source"], "synthetic_emg")
        self.assertEqual(parsed["sample_rate_hz"], 1000)
        self.assertEqual(parsed["scenario"], "LIGHT CONTRACTION")
        self.assertTrue(parsed["signal_valid"])
        self.assertIn("timestamp_unix", parsed)
        self.assertIsInstance(parsed["timestamp_unix"], (int, float))

        # Channel features validation
        self.assertIn("channels", parsed)
        self.assertIn("forearm_flexor", parsed["channels"])
        self.assertIn("forearm_extensor", parsed["channels"])

        required_feature_keys = ["raw", "filtered", "rectified", "envelope", "rms", "mav", "activation"]
        for ch_key in ["forearm_flexor", "forearm_extensor"]:
            ch_data = parsed["channels"][ch_key]
            for feat_key in required_feature_keys:
                self.assertIn(feat_key, ch_data, f"Missing {feat_key} in {ch_key} packet!")
                self.assertIsInstance(ch_data[feat_key], (int, float))

        # Gesture payload validation (Schema v2)
        self.assertIn("gesture", parsed)
        self.assertIn("current", parsed["gesture"])
        self.assertIn("event", parsed["gesture"])
        self.assertIn("confidence", parsed["gesture"])
        self.assertIn("duration_ms", parsed["gesture"])
        self.assertIsInstance(parsed["gesture"]["current"], str)
        self.assertIsInstance(parsed["gesture"]["confidence"], (int, float))

    def test_udp_clean_start_stop_lifecycle(self) -> None:
        """10. UDP sender can be enabled and disabled cleanly."""
        sender = UDPSender(host="127.0.0.1", port=5006)
        self.assertFalse(sender.is_active())

        # Start
        success = sender.start()
        self.assertTrue(success)
        self.assertTrue(sender.is_active())

        # Stop
        sender.stop()
        self.assertFalse(sender.is_active())

    def test_runs_without_receiver_offline(self) -> None:
        """11. The transmitter must not block or crash when no UDP receiver is listening."""
        sender = UDPSender(host="127.0.0.1", port=5006, rate_hz=100)
        sender.start()

        dummy_features = {
            "forearm_flexor": ChannelFeatures(raw=10.0, filtered=8.0, rectified=8.0, envelope=5.0, rms=9.0, mav=6.0, activation=0.15),
            "forearm_extensor": ChannelFeatures(raw=5.0, filtered=4.0, rectified=4.0, envelope=2.0, rms=4.0, mav=3.0, activation=0.05),
        }

        # Transmit 5 packets rapidly into localhost without any server bound
        start_time = time.time()
        for _ in range(5):
            sender.send_features(dummy_features, scenario="RELAXED", signal_valid=True)
            time.sleep(0.012)
        elapsed = time.time() - start_time

        # Transmission should be instant and non-blocking
        self.assertLess(elapsed, 0.2, "UDP transmission without listener must not block!")
        sender.stop()

    def test_loopback_reception(self) -> None:
        """Verify that an active UDP socket actually receives the exact sent packet."""
        test_port = 5026  # Isolated test port
        rx_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        rx_socket.bind(("127.0.0.1", test_port))
        rx_socket.settimeout(1.0)

        sender = UDPSender(host="127.0.0.1", port=test_port, rate_hz=100)
        sender.start()

        dummy_features = {
            "forearm_flexor": ChannelFeatures(raw=15.0, filtered=14.0, rectified=14.0, envelope=12.0, rms=16.0, mav=11.0, activation=0.35),
            "forearm_extensor": ChannelFeatures(raw=2.0, filtered=1.8, rectified=1.8, envelope=1.2, rms=2.2, mav=1.5, activation=0.04),
        }

        # Send packet
        sender.send_features(dummy_features, scenario="MODERATE CONTRACTION", signal_valid=True)

        data, _ = rx_socket.recvfrom(4096)
        rx_socket.close()
        sender.stop()

        received_json = json.loads(data.decode("utf-8"))
        self.assertEqual(received_json["scenario"], "MODERATE CONTRACTION")
        self.assertEqual(received_json["channels"]["forearm_flexor"]["activation"], 0.35)

    def test_gesture_event_bypasses_rate_limit(self) -> None:
        """A confirmed event exists on one classifier tick only; it must never be rate-limited away."""
        from data_models import GestureEvent

        test_port = 5027  # Isolated test port
        rx_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        rx_socket.bind(("127.0.0.1", test_port))
        rx_socket.settimeout(1.0)

        sender = UDPSender(host="127.0.0.1", port=test_port, rate_hz=20)
        sender.start()
        features = {
            "forearm_flexor": ChannelFeatures(raw=1.0, filtered=1.0, rectified=1.0, envelope=1.0, rms=1.0, mav=1.0, activation=0.8),
            "forearm_extensor": ChannelFeatures(raw=1.0, filtered=1.0, rectified=1.0, envelope=1.0, rms=1.0, mav=1.0, activation=0.8),
        }
        event = GestureEvent(gesture="HAND_CLENCH", timestamp=time.time(), confidence=0.9,
                             duration_ms=120.0, future_unity_command="CREATE_CUBE")
        try:
            self.assertTrue(sender.send_features(features, scenario="STRONG BOTH"))
            # Inside the 50 ms interval: a plain packet is still rate-limited ...
            self.assertFalse(sender.send_features(features, scenario="STRONG BOTH"))
            # ... but a packet carrying a newly confirmed event is transmitted.
            self.assertTrue(sender.send_features(features, scenario="STRONG BOTH", new_event=event))
            rx_socket.recvfrom(4096)
            data, _ = rx_socket.recvfrom(4096)
        finally:
            rx_socket.close()
            sender.stop()
        self.assertEqual(json.loads(data.decode("utf-8"))["gesture"]["event"], "HAND_CLENCH")
        self.assertEqual(sender.packets_sent, 2)


if __name__ == "__main__":
    unittest.main()
