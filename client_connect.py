import paho.mqtt.client as mqtt
import ssl
import os
import time
from dotenv import load_dotenv

# Track connection status and last return code
def on_connect(client, userdata, flags, rc, propos):
       if rc == 0:
           print("Connected to MQTT Broker!")
       else:
           print(f"Failed to connect, return code {rc}")
           print(f"RC meanings: 0=success, 1=wrong protocol, 2=invalid client ID, 3=server unavailable, 4=bad credentials, 5=not authorized")


# overriding on_publish callback
def on_publish(client, userdata, mid, reason_code, properties):
    try:
        print(f"Message published {mid}")
        userdata.remove(mid)
    except KeyError:
        print('Chachi messed up just this time')

class MQTTClient:
    def __init__(self) -> None:
        load_dotenv()
        broker = os.getenv("BROKER_HOST")
        # Ensure Client ID matches the Authentication Name in Azure
        auth_name = str(os.getenv("BROKER_USR")) 
        self.topic = str(os.getenv("TEMP_SENSOR_TOPIC"))
        
        self.unacked_publish = set()
        
        # Explicitly set Client ID to match your username/cert ID
        self.client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=auth_name 
        )

        # Debug: Print connection details
        print(f"USE_TLS: {os.getenv('USE_TLS')}")
        print(f"Broker: {broker}")
        print(f"Auth name: {auth_name}")
        
        self.client.on_connect = on_connect
        self.client.on_publish = on_publish
        self.client.user_data_set(self.unacked_publish)
        
        if os.getenv("USE_TLS", "false").lower() == "true":
            self.client.tls_set(
                tls_version=ssl.PROTOCOL_TLSv1_2, 
                certfile="mqtt_certs/client1-authn-ID.pem", 
                keyfile="mqtt_certs/client1-authn-ID.key"
            )
        
        # self.client.username_pw_set(auth_name)
        print(f'Connecting to {broker} as {auth_name}...')
        
        self.client.connect(host=broker, port=1883)
        self.client.loop_start()

    def publish_to_central(self, payload):
        reading_message = f"\"reading\": {payload}"
        payload_str = f"{{{self.generate_timestamp_element()}, {reading_message}}}"
        
        # USE QoS 1 (Event Grid will drop the connection on QoS 2)
        msg_info = self.client.publish(self.topic, payload_str, qos=1)
        
        if msg_info.rc == mqtt.MQTT_ERR_SUCCESS:
            self.unacked_publish.add(msg_info.mid)
            print(f"Queued message {msg_info.mid}")
        else:
            print(f"Failed to queue message: {msg_info.rc}")

    def generate_timestamp_element(self):
        return f"\"timestamp\":\"{time.time_ns()}\""