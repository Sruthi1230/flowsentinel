"""Plugin example. Any module in this folder that defines FAULTS = {name: function}
is registered automatically. The function takes (root, rng) and returns a location or None."""
from flowsentinel.injectors.faults import _where, find_all


def payload_logging(root, rng):
    cands = [e for e in find_all(root, "logger") if e.get("message") != "#[payload]"]
    if not cands:
        return None
    el = rng.choice(cands)
    el.set("message", "#[payload]")
    return _where(el)


FAULTS = {"payload_logging": payload_logging}