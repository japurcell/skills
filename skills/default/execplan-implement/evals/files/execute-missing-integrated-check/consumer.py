import json

def ingest(record):
    return json.loads(record)["name"]
