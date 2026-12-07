import socket
import struct
import threading
import json
import time
import jsonschema
from jsonschema import validate, ValidationError

# global variable to define json schema
JSON_SCHEMA = {
    "type": "object",
     "properties": {
        "sender": {"type": "string"},
        "filename": {"type": "string"},
        "filesize_bytes": {"type": "integer", "minimum": 0},
        "checksum": {"type": "string"}
     }

}

class TCPConnect:

    # header structure
    HEADER_FORMAT = ">I"
    HEADER_SIZE = struct.calcsize(HEADER_FORMAT)

    # port to listen on
    TCP_PORT = 50001
    HOST = '0.0.0.0'

    # unpacks json sent over 
    def json_unpacking(self, header, payload):
        payload_length = struct.unpack(self.HEADER_FORMAT, header)[0]
        json_string = payload.decode("utf-8")
        payload_data = json.loads(json_string)
        result = self.validate_json(JSON_SCHEMA, payload_data)
        if (result == 0):
            print(f"Expected Length: {payload_length}")
            print(f"Expected Data: {payload_data}")
        else:
            print(f"Data violates schema: {result}")

    # packs json to be sent over
    def json_packing(self, json_string):
        payload = json.dumps(json_string, separators=(",", ":")).encode("utf-8")
        header = struct.pack(self.HEADER_FORMAT, len(payload))
        return header, payload

    # ensures that json sent is in the correct format, returns 0 if yes and the error if not
    def validate_json(self, schema, raw_json):
        try:
            validate(instance=raw_json, schema=JSON_SCHEMA)
            return 0
        except jsonschema.exceptions.ValidationError as err:
            # print(f"Data violates schema: {err.message}")
            return err.message

    # connect to peer
    def connect_to_peer(self, ip_addr, json_data, port=None, timeout=5.0):
        target_port = port or self.TCP_PORT

        # validate data before sending
        validation_result = self.validate_json(JSON_SCHEMA, json_data)
        if validation_result != 0:
            print(f"[Abort] Payload violates schema: {validation_result}")
            return False

        header, payload = self.json_packing(json_data)

        # try to connect to peer and sent the payload
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(timeout)
                print(f"Connecting to {ip_addr}:{target_port}...")
                s.connect((ip_addr, target_port))

                s.sendall(header + payload)
                print(f"File successfully sent to {ip_addr}")
                return True

        except socket.timeout:
            print(f"[Error] Connection to {ip_addr}:{target_port} timed out.")
        except ConnectionRefusedError:
            print(f"[Error] Connection refused by {ip_addr}:{target_port}")
        except OSError as e:
            print(f"[Error] Could not reach {ip_addr}:{target_port}")

        return False


    # loop to listen for incoming data
    def listen(self, conn):

        # get bytes until full header and payload received
        buffer = bytearray()

        while True:
            try:
                chunk = conn.recv(4096)
                if not chunk:
                    print("\n[Disconnected]")
                    break

                buffer.extend(chunk)

                # loop in case multiple complete message arrived
                while len(buffer) >= self.HEADER_SIZE:

                    # get payload size without removing header
                    header = bytes(buffer[:self.HEADER_SIZE])
                    payload_length = struct.unpack(self.HEADER_FORMAT, header)[0]
                    total_frame_size = self.HEADER_SIZE + payload_length

                    # wait for more chunks if the full payload isn't sent yet
                    if len(buffer) < total_frame_size:
                        break

                    # when full payload arrives, extract exact payload and remove from buffer
                    payload = bytes(buffer[self.HEADER_SIZE:total_frame_size])
                    del buffer[:total_frame_size]

                    try:
                        self.json_unpacking(header, payload)
                    except (json.JSONDecodeError, UnicodeDecodeError) as e:
                        print(f"\n[Frame Decode Error]: {e}\nSend: ", end="")

            except ConnectionResetError:
                print("\n[Connection reset]")
                break

    def start_server(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((self.HOST, self.TCP_PORT))
            s.listen()
            
            while True:
                conn, addr = s.accept()
                print(f"Connected by {addr}")

                recv_thread = threading.Thread(
                    target=self.listen, args=(conn,), daemon=True
                )
                recv_thread.start()
