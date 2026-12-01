import socket
import sys
import struct
import threading
import json
import jsonschema
from jsonschema import validate, ValidationError


class TCPConnect:
    HEADER_FORMAT = ">I"
    HEADER_SIZE = struct.calcsize(HEADER_FORMAT)

    # unpacks json sent over 
    def json_unpacking(self, header, payload):
        payload_length = struct.unpack(self.HEADER_FORMAT, header)[0]
        json_string = payload.decode("utf-8")
        payload_data = json.loads(json_string)

        print(f"Expected Length: {payload_length}")
        print(f"Expect Data: {payload_data}")

    # packs json to be sent over
    def json_packing(self, json_string):
        payload = json.dumps(json_string, separators=(",", ":")).encode("utf-8")
        header = struct.pack(self.HEADER_FORMAT, len(payload))
        self.json_unpacking(header, payload)
        return

def main():
    connection = TCPConnect()
    # define json schema
    json_schema = {
        "type": "object",
        "properties": {
            "sender": {"type": "string"},
            "filename": {"type": "string"},
            "filesize_bytes": {"type": "integer", "minimum": 0},
            "checksum": {"type": "string"}
        }

    }

    raw_json = {"sender": "Arath",
                "filename": "notes.pdf",
                "filesize_bytes": 1048576,
                "checksum": "a1b2c3d4..."
    }
    # test json validation
    try:
        validate(instance=raw_json, schema=json_schema)
        print("it works!")
    except jsonschema.exceptions.ValidationError as err:
        print(f"it dont work!: {err.message}")


    raw_bytes = connection.json_packing(raw_json)

main()
