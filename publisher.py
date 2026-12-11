"""Generate and publish a random integer every 120 seconds using MQTT QoS 1.

One pending sample is held in memory during a network outage; sampling pauses
until delivery resumes. A process restart can lose the pending sample.
"""

import json
import logging
import math
import os
import random
import re
import signal
import threading
import time
from datetime import datetime, timezone
from uuid import uuid4


def main():
    import paho.mqtt.client as mqtt

    logging.Formatter.converter = time.gmtime
    logging.basicConfig(level=logging.INFO, format="%(asctime)s UTC %(message)s")
    source = os.environ.get("SOURCE_ID", "classroom-vm")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", source):
        raise ValueError("SOURCE_ID must contain 1-64 letters, digits, _ or -")
    interval = float(os.environ.get("INTERVAL_SECONDS", "120"))
    if not math.isfinite(interval) or interval <= 0:
        raise ValueError("INTERVAL_SECONDS must be a positive finite number")
    topic = f"classroom/{source}/random_number"
    stop = threading.Event()
    connected = threading.Event()
    acknowledged = threading.Event()
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: stop.set())

    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"random-number-publisher-{source}",
        protocol=mqtt.MQTTv311,
    )
    client.username_pw_set(os.environ["MQTT_USER"], os.environ["MQTT_PASSWORD"])
    client.reconnect_delay_set(min_delay=1, max_delay=30)
    client.max_inflight_messages_set(1)
    client.max_queued_messages_set(1)

    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            connected.clear()
            logging.error("MQTT connection refused: %s", reason_code)
        else:
            connected.set()
            logging.info("Connected to MQTT; generating integers from 1 to 100")

    def on_disconnect(client, userdata, flags, reason_code, properties):
        connected.clear()
        logging.warning("MQTT disconnected: %s; reconnecting", reason_code)

    def on_publish(client, userdata, mid, reason_code, properties):
        if not reason_code.is_failure:
            acknowledged.set()

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_connect_fail = lambda *_: logging.warning(
        "Cannot connect to MQTT; check the SSH tunnel and broker; retrying"
    )
    client.on_publish = on_publish
    client.connect_async(
        os.environ.get("MQTT_HOST", "127.0.0.1"),
        int(os.environ.get("MQTT_PORT", "18830")),
        keepalive=60,
    )
    client.loop_start()
    try:
        while not stop.is_set():
            if not connected.wait(timeout=5):
                logging.warning("Waiting for MQTT connection; no reading sent")
                continue
            sample = {
                "sample_id": str(uuid4()),
                "source": source,
                "random_value": random.randint(1, 100),
                "measured_at": datetime.now(timezone.utc).isoformat(),
            }
            acknowledged.clear()
            result = client.publish(topic, json.dumps(sample), qos=1, retain=False)
            if result.rc not in (mqtt.MQTT_ERR_SUCCESS, mqtt.MQTT_ERR_NO_CONN):
                raise RuntimeError(f"MQTT could not queue the reading: {result.rc}")
            # QoS 1 stays queued across network reconnects. Wait for the same
            # publication instead of creating duplicates or changing its UUID.
            while not stop.is_set() and not acknowledged.wait(timeout=5):
                logging.warning("Waiting for acknowledgement of %s", sample["sample_id"])
            if stop.is_set():
                break
            logging.info("Published random number: %s", json.dumps(sample))
            stop.wait(interval)
    finally:
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        logging.error("Publisher stopped: %s", error)
        raise SystemExit(1)
