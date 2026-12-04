#!/usr/bin/env python3
"""Apply the tested Eventlet WSGI API adapter to the installed Ryu 4.34 package.

Run explicitly after installing requirements.txt in the target virtual
environment. This edits only that environment's ryu/app/wsgi.py.
"""

from importlib import metadata, util
from pathlib import Path
import sys

RYU_VERSION = "4.34"
EVENTLET_VERSION = "0.40.4"
MARKER = "# DDMN Eventlet 0.40.4 compatibility adapter"
OLD_BLOCK = """class _AlreadyHandledResponse(Response):
    # XXX: Eventlet API should not be used directly.
    from eventlet.wsgi import ALREADY_HANDLED
    _ALREADY_HANDLED = ALREADY_HANDLED

    def __call__(self, environ, start_response):
        return self._ALREADY_HANDLED
"""
NEW_BLOCK = """class _AlreadyHandledResponse(Response):
    # DDMN Eventlet 0.40.4 compatibility adapter
    import eventlet.wsgi as _eventlet_wsgi
    _ALREADY_HANDLED = getattr(_eventlet_wsgi, "ALREADY_HANDLED", None)
    _WSGI_LOCAL = getattr(_eventlet_wsgi, "WSGI_LOCAL", None)

    def __call__(self, environ, start_response):
        if self._WSGI_LOCAL is not None:
            if getattr(self._WSGI_LOCAL, "already_handled", False):
                # Eventlet 0.30.3+ checks WSGI_LOCAL after consuming the
                # response iterable; an empty iterable preserves that API.
                return ()
            raise RuntimeError("Ryu websocket response was not marked handled")
        if self._ALREADY_HANDLED is None:
            raise RuntimeError("Eventlet exposes no supported WSGI handled API")
        return self._ALREADY_HANDLED
"""


def apply_compatibility(wsgi_path, ryu_version, eventlet_version):
    """Patch exactly the known Ryu 4.34 class; refuse unknown source versions."""
    if ryu_version != RYU_VERSION:
        raise RuntimeError("expected Ryu %s, found %s" % (RYU_VERSION, ryu_version))
    if eventlet_version != EVENTLET_VERSION:
        raise RuntimeError(
            "expected Eventlet %s, found %s" % (EVENTLET_VERSION, eventlet_version)
        )
    path = Path(wsgi_path)
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        return False
    if source.count(OLD_BLOCK) != 1:
        raise RuntimeError(
            "installed Ryu WSGI source does not match the audited 4.34 block"
        )
    path.write_text(source.replace(OLD_BLOCK, NEW_BLOCK), encoding="utf-8")
    return True


def main():
    try:
        ryu_version = metadata.version("ryu")
        eventlet_version = metadata.version("eventlet")
        spec = util.find_spec("ryu")
        if spec is None or not spec.submodule_search_locations:
            raise RuntimeError("the installed Ryu package could not be located")
        wsgi_path = Path(next(iter(spec.submodule_search_locations))) / "app" / "wsgi.py"
        changed = apply_compatibility(wsgi_path, ryu_version, eventlet_version)
    except (metadata.PackageNotFoundError, OSError, RuntimeError) as exc:
        print("Ryu/Eventlet compatibility setup failed: %s" % exc, file=sys.stderr)
        return 1
    print(
        "%s Ryu %s Eventlet compatibility adapter in %s"
        % ("Applied" if changed else "Already present:", ryu_version, wsgi_path)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
