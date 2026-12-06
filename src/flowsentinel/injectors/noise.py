from lxml import etree

from flowsentinel.injectors.faults import find_all, local


def add_noise(root, rng):
    for flow in find_all(root, "flow"):
        if rng.random() < 0.6:
            ns = etree.QName(flow).namespace
            logger = flow.makeelement(
                f"{{{ns}}}logger",
                {"level": "DEBUG", "message": f"trace-{rng.randint(1000, 9999)}"},
                nsmap={None: ns},
            )
            body = [c for c in flow if local(c) != "error-handler"]
            flow.insert(rng.randint(1, len(body)), logger)