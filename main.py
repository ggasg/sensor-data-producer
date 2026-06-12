import sys
from threading import Thread
from smbus2 import SMBus
import utils as u
from bmp180 import Sensor
import time
import json
from client_connect import MQTTClient


def read_in_thread(mqtt, sensor, location, stop):
    while True:
        payload = sensor.read_sensor_data()
        payload['location'] = location
        mqtt.publish_to_central(json.dumps(payload))
        # Wait 5 seconds to allow input or finish current thread
        time.sleep(5)
        if stop():
            print('Ok now leaving')
            break
    print('Thread signing off...')


import signal

def main():
    stop_threads = False
    bus = SMBus(1)
    sensor = Sensor(bus)
    location_info = u.get_location()
    mqtt_client = MQTTClient()
    
    # Handle SIGTERM for graceful shutdown
    def signal_handler(sig, frame):
        nonlocal stop_threads
        print('\nShutdown signal received')
        stop_threads = True
    
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)
    
    process = Thread(target=read_in_thread, args=(mqtt_client, sensor, location_info, lambda: stop_threads))
    
    try:
        print('Running in background. Use "kill <pid>" or CTRL-C to stop')
        process.start()
        # Instead of input(), just wait for the thread
        process.join()
    except KeyboardInterrupt:
        print('Aborted')
        stop_threads = True
        process.join()
    finally:
        mqtt_client.client.disconnect()
        mqtt_client.client.loop_stop()
        
if __name__ == '__main__':
    main()
