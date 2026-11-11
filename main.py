import argparse
import logging
import math
import signal
import time

from smbus2 import SMBus

from bmp180 import Sensor
from client_connect import MQTTClient
from utils import get_location


def positive_seconds(value):
    try:
        seconds = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError("expected a number of seconds") from None
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError("expected a finite, positive interval")
    return seconds


def publish_readings(sensor, mqtt, location, interval):
    while True:
        started = time.monotonic()
        reading = sensor.read_sensor_data()
        reading["location"] = location
        mqtt.publish_to_central(reading)
        time.sleep(max(0, interval - (time.monotonic() - started)))


def main():
    parser = argparse.ArgumentParser(description="Publish BMP180 readings over MQTT.")
    parser.add_argument(
        "--interval",
        type=positive_seconds,
        default=2.0,
        help="target seconds between readings (default: %(default)s)",
    )
    parser.add_argument(
        "--log-level",
        choices=("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"),
        default="INFO",
        help="minimum console log level (default: %(default)s)",
    )
    args = parser.parse_args()
    logging.basicConfig(
        level=args.log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    def request_stop(signum, frame):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, request_stop)
    try:
        with SMBus(1) as bus:
            sensor = Sensor(bus)
            location = get_location()
            with MQTTClient() as mqtt:
                publish_readings(sensor, mqtt, location, args.interval)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
