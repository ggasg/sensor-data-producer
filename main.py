import sys
from threading import Thread, Event
from smbus2 import SMBus
import utils as u
from bmp180 import Sensor
import time
import json
from client_connect import MQTTClient
import signal

def read_in_thread(mqtt, sensor, location, stop_event):
    while not stop_event.is_set():
        payload = sensor.read_sensor_data()
        payload['location'] = location
        mqtt.publish_to_central(json.dumps(payload))
        # wait up to 5s but wake early if stop_event is set
        if stop_event.wait(timeout=5):
            break
    print('Thread signing off...')

def main():
    stop_event = Event()
    # handle SIGINT/SIGTERM from the OS
    def _signal_handler(signum, frame):
        stop_event.set()
    signal.signal(signal.SIGINT, _signal_handler)
    signal.signal(signal.SIGTERM, _signal_handler)

    bus = SMBus(1)
    sensor = Sensor(bus)
    location_info = u.get_location()
    mqtt_client = MQTTClient()

    worker = Thread(target=read_in_thread, args=(mqtt_client, sensor, location_info, stop_event))
    try:
        print('At any time, submit q to exit program, CTRL-C to abort')
        worker.start()
        while not stop_event.is_set():
            try:
                choice = input()
            except EOFError:
                # treat EOF (Ctrl-D) as exit
                stop_event.set()
                break
            if choice and choice.lower() == 'q':
                stop_event.set()
                break
    except KeyboardInterrupt:
        stop_event.set()
    finally:
        # ensure worker exits and resources are cleaned
        worker.join(timeout=10)
        try:
            mqtt_client.client.disconnect()
        except Exception:
            pass
        try:
            mqtt_client.client.loop_stop()
        except Exception:
            pass
        try:
            bus.close()
        except Exception:
            pass

if __name__ == '__main__':
    main()