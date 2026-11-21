import json
import socket
import time
from udp_sender import UDPSender

def main():
    # Setup receiver socket
    recv_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    recv_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    recv_sock.bind(("127.0.0.1", 5005))
    recv_sock.settimeout(2.0)

    # Setup sender
    sender = UDPSender(host="127.0.0.1", port=5005)
    assert sender.start(), "Failed to start UDPSender"

    dummy_activities = {"Fp1": 0.312, "Fp2": 0.285, "C3": 0.421, "O1": 0.554}
    dummy_metrics = {
        "band_powers": {"delta": 10.5, "theta": 15.2, "alpha": 45.8, "beta": 12.1},
        "relative_powers": {"delta": 0.125, "theta": 0.182, "alpha": 0.548, "beta": 0.145},
        "activity_index": 0.693,
    }

    # Send packets
    time.sleep(0.06)
    sent = sender.send_metrics(dummy_activities, dummy_metrics)
    assert sent, "send_metrics returned False"

    # Receive packet
    data, addr = recv_sock.recvfrom(2048)
    packet = json.loads(data.decode("utf-8"))
    print("Received UDP packet:", json.dumps(packet, indent=2))

    assert "timestamp" in packet, "Missing timestamp"
    assert "channels" in packet, "Missing channels"
    assert "bands" in packet, "Missing bands"
    assert "relative_bands" in packet, "Missing relative_bands"
    assert "activity_index" in packet, "Missing activity_index"
    assert packet["channels"]["Fp1"] == 0.312
    assert packet["bands"]["alpha"] == 45.8
    assert packet["activity_index"] == 0.693

    sender.stop()
    recv_sock.close()
    print("UDP Sender and Receiver test PASSED successfully!")

if __name__ == "__main__":
    main()
