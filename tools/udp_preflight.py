
import json
import socket
import threading
import time

stop_event = threading.Event()
packet_counts = {"EEG": 0, "EMG": 0}


def listen(name, port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", port))
    sock.settimeout(0.5)

    print(f"[{name}] Listening on UDP port {port}")

    last_report = 0

    try:
        while not stop_event.is_set():
            try:
                data, address = sock.recvfrom(65535)
            except socket.timeout:
                continue

            try:
                packet = json.loads(data.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                print(f"[{name}] Invalid JSON packet")
                continue

            packet_counts[name] += 1
            now = time.monotonic()

            if packet_counts[name] == 1 or now - last_report >= 2:
                if name == "EEG":
                    bands = packet.get("relative_bands", {})
                    print(
                        f"[EEG] packets={packet_counts[name]} "
                        f"alpha={bands.get('alpha')} "
                        f"beta={bands.get('beta')} "
                        f"activity={packet.get('activity_index')}"
                    )
                else:
                    gesture = packet.get("gesture", {})
                    print(
                        f"[EMG] packets={packet_counts[name]} "
                        f"gesture={gesture.get('current')} "
                        f"event={gesture.get('event')} "
                        f"valid={packet.get('signal_valid')}"
                    )

                last_report = now

    finally:
        sock.close()


threads = [
    threading.Thread(target=listen, args=("EEG", 5005)),
    threading.Thread(target=listen, args=("EMG", 5006)),
]

for thread in threads:
    thread.start()

print("\nTesting both streams for 15 seconds...\n")

try:
    time.sleep(15)
finally:
    stop_event.set()

for thread in threads:
    thread.join()

print("\n========== UDP TEST SUMMARY ==========")
for name, count in packet_counts.items():
    print(f"{name}: {count} packets received")

if all(packet_counts.values()):
    print("SUCCESS: Both streams are transmitting.")
else:
    print("WARNING: One or both streams did not deliver packets.")
