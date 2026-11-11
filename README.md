# Sensor data producer

This app reads a BMP180 on Raspberry Pi I²C bus 1 and publishes temperature,
pressure, and altitude over MQTT. It fetches location data from ipinfo.io at startup.

## Run on the Raspberry Pi

Enable I²C and make sure your user can access `/dev/i2c-1`. With uv installed,
run these commands from the project directory. The project requires Python 3.11
or newer.

```sh
uv sync --locked
uv run --locked main.py
```

Set the MQTT settings in the environment or in a local `.env` file.

```dotenv
BROKER_HOST=your-laptop-hostname-or-ip
BROKER_USR=your-mqtt-username
BROKER_PWD=your-mqtt-password
TEMP_SENSOR_TOPIC=your-existing-topic
```

The app connects to port 8883 and publishes with QoS 2. It takes the first reading
immediately and targets one reading every 2 seconds by default. To change the
interval, pass a positive number of seconds.

```sh
uv run --locked main.py --interval 3
```

Shorter intervals are limited by the sensor conversion time and MQTT
acknowledgment. Press Ctrl+C to stop. A service can stop the app with SIGTERM.

The console shows each reading at INFO level after MQTT acknowledgment. Each
entry includes the topic and the JSON payload sent to the broker. To suppress
routine publish logs, run `uv run --locked main.py --log-level WARNING`.
