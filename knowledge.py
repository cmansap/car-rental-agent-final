import json
from pathlib import Path
POLICIES = json.loads(Path(__file__).with_name('policies.json').read_text())
def search_policy(topic):
    return POLICIES.get(topic, 'Policy unavailable; escalate to support.')
