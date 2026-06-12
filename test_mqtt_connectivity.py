"""
Simple integration test to verify MQTT connectivity.
Tests connection to MQTT broker using configuration from .env file.
Bypasses sensor data reading - only tests connectivity.
"""
import time
import pytest
from client_connect import MQTTClient


def test_mqtt_connectivity():
    """Test basic MQTT connectivity without reading sensor data."""
    connected = False
    last_rc = None
    mqtt_client = None
    conn_exception = None

    try:
        # Create MQTT client instance (this may start connection in constructor)
        mqtt_client = MQTTClient()

        # Track connection status and last return code
        def on_connect(client, userdata, flags, rc, propos):
            nonlocal connected, last_rc
            last_rc = rc
            connected = (rc == 0)
            if rc == 0:
                print("Connected to Azure Event Grid MQTT Broker!")
            else:
                print(f"Failed to connect, return code {rc}")

        # Install our diagnostic on_connect handler
        mqtt_client.client.on_connect = on_connect

        # Wait for connection (max 10 seconds)
        timeout = 10
        start_time = time.time()
        while not connected and (time.time() - start_time) < timeout:
            try:
                if mqtt_client.client.is_connected():
                    connected = True
                    break
            except Exception:
                # ignore transient errors while probing
                pass
            time.sleep(0.1)

        # If not connected, try one reconnect to capture any exception for diagnostics
        if not connected:
            try:
                mqtt_client.client.reconnect()
                # wait briefly for on_connect
                start_time = time.time()
                while not connected and (time.time() - start_time) < 5:
                    time.sleep(0.1)
            except Exception as e:
                conn_exception = e

        if not connected:
            # Collect simple diagnostics without assuming private attrs
            broker = getattr(mqtt_client.client, '_host', getattr(mqtt_client, 'broker', 'unknown'))
            port = getattr(mqtt_client.client, '_port', 'unknown')
            username = getattr(mqtt_client.client, 'username', getattr(mqtt_client, 'username', 'unknown'))
            topic = getattr(mqtt_client, 'topic', 'unknown')
            tls_info = 'yes' if any(name.startswith('tls') for name in dir(mqtt_client.client) if 'tls' in name) else 'unknown'

            diag_lines = [
                f"Connected: {connected}",
                f"Last on_connect rc: {last_rc}",
                f"Broker: {broker}",
                f"Port: {port}",
                f"Username: {username}",
                f"Topic: {topic}",
                f"TLS configured: {tls_info}",
            ]
            if conn_exception is not None:
                diag_lines.append(f"Connect exception: {repr(conn_exception)}")

            diag = "; ".join(diag_lines)
            assert connected, f"Failed to connect to MQTT broker — diagnostics: {diag}"
    finally:
        # Clean up
        if mqtt_client is not None:
            try:
                mqtt_client.client.disconnect()
                mqtt_client.client.loop_stop()
            except Exception:
                pass


if __name__ == "__main__":
    test_mqtt_connectivity()
    print("Integration test completed successfully!")
