import paho.mqtt.client as mqtt
import time

def on_connect(client, userdata, flags, rc, props):
    print(f"on_connect called: rc={rc}")

def on_publish(client, userdata, mid, rc, props):
    print(f"on_publish called: mid={mid}, rc={rc}")

def on_disconnect(client, userdata, rc, props):
    print(f"on_disconnect called: rc={rc}")

client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
client.on_connect = on_connect
client.on_publish = on_publish
client.on_disconnect = on_disconnect

print("Connecting...")
client.connect("192.168.86.214", 1883, 60)
client.loop_start()

print("Waiting for connection...")
time.sleep(2)  # Give it time to connect

print("Publishing...")
msg = client.publish("test/topic", "hello", qos=1)
print(f"Published: rc={msg.rc}, mid={msg.mid}, is_published={msg.is_published()}")

time.sleep(2)  # Wait for publish to complete
client.loop_stop()
client.disconnect()