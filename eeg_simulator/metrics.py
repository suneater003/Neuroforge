"""
Performance and System Metrics Tracker Module.
Tracks FPS via Pygame Clock, DSP execution latency, UDP packet statistics, and test bench diagnostic telemetry.
"""

import time
from typing import Dict


class PerformanceTracker:
    """Real-time performance diagnostic tracker for 60 FPS EEG Test Bench."""

    def __init__(self) -> None:
        self.start_time = time.time()
        self.last_frame_time = time.perf_counter()

        # FPS calculation (driven directly by Pygame clock.get_fps())
        self.fps: float = 60.0

        # Latency tracking
        self.dsp_latency_ms: float = 0.0
        self.dsp_latency_avg_ms: float = 4.0
        self._latency_alpha: float = 0.1  # smoothing factor

        # UDP statistics
        self.udp_packet_rate: float = 0.0
        self.udp_total_packets: int = 0
        self.udp_bytes_sent: int = 0
        self.udp_active: bool = False
        self.udp_send_errors: int = 0
        self.udp_socket_errors: int = 0
        self.udp_last_successful_send_time: float = 0.0
        self.udp_last_error: str = ""

        # Signal acquisition metrics
        self.total_samples_generated: int = 0
        self.sampling_rate: int = 256
        self.num_channels: int = 4

    def update_fps(self, clock_fps: float) -> None:
        """Update FPS directly from Pygame clock.get_fps()."""
        if clock_fps > 0:
            self.fps = clock_fps
        else:
            self.fps = 60.0

    def update_frame(self) -> None:
        """Frame tick hook for backward compatibility with headless test runners."""
        pass

    def update_dsp_latency(self, latency_ms: float) -> None:
        """Update DSP processing cycle latency."""
        self.dsp_latency_ms = latency_ms
        self.dsp_latency_avg_ms = (
            (1.0 - self._latency_alpha) * self.dsp_latency_avg_ms
            + self._latency_alpha * latency_ms
        )

    def update_udp_stats(
        self,
        active: bool,
        rate: float,
        total: int,
        bytes_sent: int,
        send_errors: int = 0,
        socket_errors: int = 0,
        last_successful_send_time: float = 0.0,
        last_error: str = "",
    ) -> None:
        """Update UDP network streaming statistics."""
        self.udp_active = active
        self.udp_packet_rate = rate
        self.udp_total_packets = total
        self.udp_bytes_sent = bytes_sent
        self.udp_send_errors = send_errors
        self.udp_socket_errors = socket_errors
        self.udp_last_successful_send_time = last_successful_send_time
        self.udp_last_error = last_error

    def record_samples(self, n: int) -> None:
        self.total_samples_generated += n

    def get_summary_strings(self) -> Dict[str, str]:
        """Return formatted diagnostic telemetry strings for UI display."""
        elapsed_sec = int(time.time() - self.start_time)
        hrs = elapsed_sec // 3600
        mins = (elapsed_sec % 3600) // 60
        secs = elapsed_sec % 60
        uptime_str = f"{hrs:02d}:{mins:02d}:{secs:02d}"

        fps_display = int(round(self.fps)) if self.fps > 0 else 60

        return {
            "fps": f"FPS: {fps_display}",
            "processing": f"DSP: {self.dsp_latency_avg_ms:.1f} ms",
            "udp": "UDP: ACTIVE" if self.udp_active else "UDP: STANDBY",
            "udp_detailed": f"UDP: ACTIVE ({self.udp_packet_rate:.1f} pkt/s)" if self.udp_active else "UDP: STANDBY",
            "channels": f"Channels: {self.num_channels}",
            "sampling": f"Sampling: {self.sampling_rate} Hz",
            "uptime": f"Session: {uptime_str}",
            "packets": f"Packets: {self.udp_total_packets}",
            "udp_errors": f"UDP errors: {self.udp_send_errors} (socket {self.udp_socket_errors})",
            "udp_last_send": (
                f"Last send: {self.udp_last_successful_send_time:.3f}"
                if self.udp_last_successful_send_time > 0 else "Last send: N/A"
            ),
        }
