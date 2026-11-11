import json
import logging
import os
import ssl
import time

from dotenv import load_dotenv
from paho.mqtt import client as mqtt


logger = logging.getLogger(__name__)


class MQTTClient:
    def __init__(self):
        load_dotenv()
        broker = os.getenv("BROKER_HOST")
        self.topic = os.getenv("TEMP_SENSOR_TOPIC")
        if not broker or not self.topic:
            raise ValueError("Set BROKER_HOST and TEMP_SENSOR_TOPIC before starting")

        self.broker = broker
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        # Preserve the existing MQTT proxy TLS configuration.
        # self.client.tls_set_context(ssl.SSLContext(ssl.PROTOCOL_TLS))
        # self.client.username_pw_set(os.getenv("BROKER_USR"), os.getenv("BROKER_PWD"))
        will_message = f'"timestamp":"{time.time_ns()}", "Client Disconnect"'
        self.client.will_set(self.topic, will_message, qos=2, retain=False)

    def __enter__(self):
        logger.info("Connecting to MQTT broker %s", self.broker)
        self.client.connect(host=self.broker, port=1883)
        try:
            self.client.loop_start()
        except BaseException:
            self.close()
            raise
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def close(self):
        try:
            self.client.disconnect()
        finally:
            self.client.loop_stop()

    def publish_to_central(self, reading):
        payload = json.dumps({"timestamp": str(time.time_ns()), "reading": reading})
        message = self.client.publish(self.topic, payload, qos=2)
        message.wait_for_publish(timeout=10)
        if not message.is_published():
            raise TimeoutError("MQTT publish was not acknowledged within 10 seconds")
        logger.info("Published to %s: %s", self.topic, payload)
