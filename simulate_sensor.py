#!/usr/bin/env python3
"""
simulate_sensor.py - a Mac-runnable BMP180 sensor simulator.

Publishes the SAME MQTT envelope as the real sensor (see
client_connect.publish_to_central + main.read_in_thread):

    {"timestamp": "<time_ns>",
     "reading": {"chip_id": int, "altitude": float, "pressure": float,
                 "temperature": [celsius, fahrenheit],
                 "location": {"city": str, "region": str, "loc": "lat,lng"}}}

so a single Materialize source parses both the simulator and the Pi.

It can run calm traffic or inject anomalies on demand, and prints ground-truth
markers (NORMAL / *ANOMALY*) to the console so you can confirm Materialize
detects anomalies rather than being told about them (the payload carries no
anomaly flag, exactly like the real sensor).

Broker settings come from the same .env the real publisher uses
(BROKER_HOST, TEMP_SENSOR_TOPIC, USE_TLS), overridable via flags.

Examples:
    python simulate_sensor.py --dry-run                 # print payloads, no broker
    python simulate_sensor.py                           # calm, 1 device, every 5s
    python simulate_sensor.py --devices 3 --scenario spikes
    python simulate_sensor.py --scenario heatwave --count 60
"""
from __future__ import annotations

import argparse
import json
import os
import random
import signal
import sys
import time

# Plausible fixed locations for simulated devices (extend as you like).
LOCATIONS = [
    {"city": "Berlin", "region": "Berlin", "loc": "52.5200,13.4050"},
    {"city": "Madrid", "region": "Madrid", "loc": "40.4168,-3.7038"},
    {"city": "Austin", "region": "Texas", "loc": "30.2672,-97.7431"},
    {"city": "Reykjavik", "region": "Capital", "loc": "64.1466,-21.9426"},
]

# Scenario presets: (anomaly_rate, anomaly_magnitude_c, drift_per_reading_c)
SCENARIOS = {
    "calm":     (0.0,  0.0, 0.0),
    "spikes":   (0.05, 12.0, 0.0),   # ~5% of readings spike by 12-24C
    "heatwave": (0.0,  0.0, 0.15),   # slow sustained upward drift
    "noisy":    (0.15, 6.0, 0.0),    # frequent smaller anomalies
}


class Device:
    """One simulated sensor: a temperature random walk + anomaly injection."""

    def __init__(self, idx: int, baseline: float, noise: float,
                 anomaly_rate: float, anomaly_mag: float, drift: float, rng: random.Random):
        self.idx = idx
        self.chip_id = 85  # BMP180 default chip id (0x55)
        self.location = LOCATIONS[idx % len(LOCATIONS)]
        self.client_label = f"sim-{idx:02d}-{self.location['city'].lower()}"
        self.temp_c = baseline
        self.baseline = baseline
        self.noise = noise
        self.anomaly_rate = anomaly_rate
        self.anomaly_mag = anomaly_mag
        self.drift = drift
        self.rng = rng

    def next_reading(self) -> tuple[dict, bool]:
        # Mean-reverting random walk so values stay realistic over time.
        self.temp_c += self.drift
        self.temp_c += self.rng.gauss(0, self.noise)
        self.temp_c += (self.baseline + self.drift_accumulated() - self.temp_c) * 0.05

        is_anomaly = self.rng.random() < self.anomaly_rate
        reported_c = self.temp_c
        if is_anomaly:
            sign = self.rng.choice((-1, 1))
            reported_c = self.temp_c + sign * self.rng.uniform(self.anomaly_mag, 2 * self.anomaly_mag)

        reported_f = reported_c * 1.8 + 32
        # Pressure/altitude: plausible values with mild noise (not anomaly targets).
        pressure = 1013.25 + self.rng.gauss(0, 0.8)
        altitude = 44330 * (1 - (pressure / 1013.25) ** 0.1903)

        reading = {
            "chip_id": self.chip_id,
            "altitude": round(altitude, 4),
            "pressure": round(pressure, 4),
            "temperature": [round(reported_c, 4), round(reported_f, 4)],
            "location": self.location,
        }
        return reading, is_anomaly

    # heatwave drift accumulates against the reversion target
    _drift_total = 0.0
    def drift_accumulated(self) -> float:
        self._drift_total += self.drift
        return self._drift_total


def build_envelope(reading: dict) -> str:
    """Match client_connect.publish_to_central exactly: timestamp + reading."""
    return json.dumps({"timestamp": str(time.time_ns()), "reading": reading})


def make_client(host: str, port: int, client_id: str, use_tls: bool):
    import paho.mqtt.client as mqtt  # lazy import so --dry-run needs no paho
    import ssl

    client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                         client_id=client_id)

    def on_connect(c, u, flags, rc, props):
        print("Connected to MQTT broker" if rc == 0 else f"Connect failed rc={rc}")

    client.on_connect = on_connect
    if use_tls:
        client.tls_set(tls_version=ssl.PROTOCOL_TLSv1_2)
    client.connect(host=host, port=port)
    client.loop_start()
    return client


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scenario", choices=list(SCENARIOS), default="calm",
                    help="anomaly preset (default: calm)")
    ap.add_argument("--devices", type=int, default=1, help="number of simulated sensors")
    ap.add_argument("--interval", type=float, default=5.0, help="seconds between readings")
    ap.add_argument("--count", type=int, default=0, help="readings per device (0 = run forever)")
    ap.add_argument("--baseline", type=float, default=21.0, help="baseline temperature in C")
    ap.add_argument("--noise", type=float, default=0.4, help="per-reading gaussian noise (C)")
    ap.add_argument("--anomaly-rate", type=float, default=None, help="override scenario anomaly rate")
    ap.add_argument("--anomaly-magnitude", type=float, default=None, help="override scenario spike size (C)")
    ap.add_argument("--seed", type=int, default=None, help="RNG seed for reproducible runs")
    ap.add_argument("--dry-run", action="store_true", help="print payloads, do not connect")
    # broker overrides (otherwise from .env)
    ap.add_argument("--broker-host", default=None)
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--topic", default=None)
    args = ap.parse_args()

    rate, mag, drift = SCENARIOS[args.scenario]
    if args.anomaly_rate is not None:
        rate = args.anomaly_rate
    if args.anomaly_magnitude is not None:
        mag = args.anomaly_magnitude

    rng = random.Random(args.seed)

    # Resolve broker config from flags or .env (same vars as the real publisher).
    host = args.broker_host
    topic = args.topic
    use_tls = False
    if not args.dry_run:
        try:
            from dotenv import load_dotenv
            load_dotenv()
        except ImportError:
            pass
        host = host or os.getenv("BROKER_HOST")
        topic = topic or os.getenv("TEMP_SENSOR_TOPIC", "sensors/temperature")
        use_tls = os.getenv("USE_TLS", "false").lower() == "true"
        if not host:
            print("error: no broker host. Set BROKER_HOST in .env or pass --broker-host.",
                  file=sys.stderr)
            return 2
    topic = topic or "sensors/temperature"

    devices = [Device(i, args.baseline, args.noise, rate, mag, drift, rng)
               for i in range(args.devices)]

    client = None
    if not args.dry_run:
        client = make_client(host, args.port,
                             client_id=f"sensor-sim-{rng.randint(1000, 9999)}",
                             use_tls=use_tls)

    stop = {"flag": False}
    signal.signal(signal.SIGINT, lambda *_: stop.update(flag=True))
    signal.signal(signal.SIGTERM, lambda *_: stop.update(flag=True))

    print(f"scenario={args.scenario} devices={args.devices} interval={args.interval}s "
          f"topic={topic} {'(dry-run)' if args.dry_run else 'host='+host}")

    n, anomalies = 0, 0
    try:
        while not stop["flag"]:
            for d in devices:
                reading, is_anom = d.next_reading()
                envelope = build_envelope(reading)
                anomalies += int(is_anom)
                tag = "*ANOMALY*" if is_anom else "NORMAL   "
                c = reading["temperature"][0]
                print(f"{tag} {d.client_label:>22}  {c:6.2f}C")
                if args.dry_run:
                    print("           " + envelope)
                else:
                    client.publish(topic, envelope, qos=1)
            n += 1
            if args.count and n >= args.count:
                break
            time.sleep(args.interval)
    finally:
        if client is not None:
            client.loop_stop()
            client.disconnect()
        print(f"\nsent {n} rounds x {args.devices} device(s); {anomalies} anomalies injected")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
