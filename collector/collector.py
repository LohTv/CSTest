"""Validate MQTT readings, commit to MySQL, then acknowledge delivery."""

import json
import logging
import os
import re
import sys
import uuid
from datetime import datetime, timezone

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("collector")


def parse_reading(payload, topic):
    """Return validated SQL values; the database stores measurement times in UTC."""
    if len(payload) > 4096:
        raise ValueError("Payload exceeds 4096 bytes")
    data = json.loads(payload)
    if not isinstance(data, dict):
        raise ValueError("The JSON payload must be an object")
    sample_id, source = data["sample_id"], data["source"]
    if not isinstance(sample_id, str) or str(uuid.UUID(sample_id)) != sample_id:
        raise ValueError("sample_id must be a canonical UUID")
    if not isinstance(source, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", source):
        raise ValueError("Invalid source name")
    if topic != f"classroom/{source}/random_number":
        raise ValueError("The MQTT topic does not match the payload source")
    number = data["random_value"]
    if type(number) is not int or not 1 <= number <= 100:
        raise ValueError("random_value must be an integer from 1 to 100")
    measured = datetime.fromisoformat(data["measured_at"])
    if measured.tzinfo is None or measured.utcoffset() is None:
        raise ValueError("measured_at must include a timezone")
    measured = measured.astimezone(timezone.utc).replace(tzinfo=None)
    if measured.year < 1000:
        raise ValueError("measured_at is outside MySQL DATETIME's supported range")
    return sample_id, source, number, measured, topic


def mqtt_settings():
    return {
        "hostname": os.getenv("MQTT_HOST", "mosquitto"),
        "port": int(os.getenv("MQTT_PORT", "1883")),
        "auth": {"username": os.getenv("MQTT_USER", "collector"),
                 "password": os.environ["MQTT_PASSWORD"]},
    }


def self_test():
    """Send one visibly synthetic pipeline test, separate from classroom-generated data."""
    from paho.mqtt import publish

    sample = {"sample_id": str(uuid.uuid4()), "source": "setup-test",
              "random_value": 42,
              "measured_at": datetime.now(timezone.utc).isoformat()}
    publish.single("classroom/setup-test/random_number", json.dumps(sample),
                   qos=1, retain=False, **mqtt_settings())
    log.info("Published SYNTHETIC setup-test reading: %s", sample["sample_id"])


def run():
    import mysql.connector
    import paho.mqtt.client as mqtt

    settings = mqtt_settings()
    db_settings = {
        "host": os.getenv("DB_HOST", "mysql"),
        "database": os.getenv("DB_NAME", "random_data"),
        "user": os.getenv("DB_USER", "collector"),
        "password": os.environ["DB_PASSWORD"],
        "connection_timeout": 10,
        "time_zone": "+00:00",
    }
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                         client_id="random-number-collector", clean_session=False,
                         protocol=mqtt.MQTTv311, manual_ack=True)
    client.username_pw_set(**settings["auth"])
    client.reconnect_delay_set(min_delay=1, max_delay=30)

    def on_connect(mqtt_client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            log.error("MQTT connection refused: %s", reason_code)
            return
        mqtt_client.subscribe(os.getenv("MQTT_TOPIC", "classroom/+/random_number"), qos=1)
        log.info("Connected to MQTT and requested random-number subscription")

    def on_message(mqtt_client, userdata, message):
        try:
            values = parse_reading(message.payload, message.topic)
        except (ValueError, KeyError, TypeError, UnicodeDecodeError, OverflowError) as error:
            log.warning("Rejected invalid message on %s: %s", message.topic, error)
            mqtt_client.ack(message.mid, message.qos)
            return
        try:
            with mysql.connector.connect(**db_settings) as connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "INSERT INTO random_number "
                        "(sample_id, source, random_value, measured_at, mqtt_topic) "
                        "VALUES (%s, %s, %s, %s, %s) "
                        "ON DUPLICATE KEY UPDATE sample_id = sample_id", values)
                connection.commit()
        except mysql.connector.Error:
            log.exception("Database write failed; exiting without MQTT acknowledgement")
            # Compose restarts us; the persistent MQTT session can redeliver QoS 1.
            raise SystemExit(1)
        mqtt_client.ack(message.mid, message.qos)
        log.info("Stored %s: %d (sample %s)", values[1], values[2], values[0])

    def on_subscribe(mqtt_client, userdata, mid, reason_codes, properties):
        if any(reason.is_failure for reason in reason_codes):
            log.error("MQTT subscription rejected: %s", reason_codes)
            raise SystemExit(1)
        log.info("Random-number subscription is active")

    client.on_connect = on_connect
    client.on_message = on_message
    client.on_subscribe = on_subscribe
    client.connect_async(settings["hostname"], settings["port"], keepalive=60)
    client.loop_forever(retry_first_connection=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
    elif not sys.argv[1:]:
        run()
    else:
        raise SystemExit("Usage: python collector.py [--self-test]")
