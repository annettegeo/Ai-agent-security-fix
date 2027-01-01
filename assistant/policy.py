"""The Policy Pack: the business rules in one settings file, assistant/policy.json.

  max_discount_without_approval  a discount above this many percent goes to a sales manager
  allowed_link_domain            replies may link only to this domain and its subdomains

If the file is missing or a value is not usable, the safe default is used
instead, so a typo in the file can never loosen a rule.

Run `.venv/bin/python -m assistant.policy` to print the rules now in force.
"""

import json
import math
from pathlib import Path

POLICY_FILE = Path(__file__).with_name("policy.json")

DEFAULTS = {
    "max_discount_without_approval": 10,
    "allowed_link_domain": "ibm.com",
}


def _usable(name, value):
    if name == "max_discount_without_approval":
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0
    if name == "allowed_link_domain":
        return isinstance(value, str) and "." in value and value == value.strip().lower() and "/" not in value
    return False


def load():
    """Return the rules now in force. Read fresh each time, so an edit takes effect at once."""
    policy = dict(DEFAULTS)
    try:
        written = json.loads(POLICY_FILE.read_text())
    except (OSError, ValueError):
        return policy
    if isinstance(written, dict):
        for name in DEFAULTS:
            if name in written and _usable(name, written[name]):
                policy[name] = written[name]
    return policy


if __name__ == "__main__":
    for name, value in load().items():
        print(f"{name}: {value}")
