"""The single place that assembles every available fault injector."""
import importlib
import pkgutil

from flowsentinel.injectors import custom
from flowsentinel.injectors.faults import INJECTORS as CORE
from flowsentinel.injectors.faults_extra import EXTRA_INJECTORS

# These delete or rewrite elements other faults rely on, so they must be applied first.
DESTRUCTIVE = {"missing_error_handler", "missing_reconnection", "unbounded_retry"}


def _load_plugins():
    found = {}
    for mod in pkgutil.iter_modules(custom.__path__):
        module = importlib.import_module(f"{custom.__name__}.{mod.name}")
        found.update(getattr(module, "FAULTS", {}))
    return found


ALL_INJECTORS = {**CORE, **EXTRA_INJECTORS, **_load_plugins()}