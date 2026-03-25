import json
import os

config_path = os.path.join(os.path.dirname(__file__), '..', 'cfg.json')
with open(config_path) as config_file:
    config = json.load(config_file)