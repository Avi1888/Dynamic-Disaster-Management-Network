"""Toggle the controller's emergency mode through its local REST API."""

import json
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def main():
    if len(sys.argv) != 2 or sys.argv[1].lower() not in ("on", "off", "status"):
        print("Usage: python3 scripts/set_emergency_mode.py on|off|status")
        return 2

    mode = sys.argv[1].lower()
    method = "GET" if mode == "status" else "POST"
    url = (
        "http://127.0.0.1:8080/emergency/status"
        if mode == "status"
        else "http://127.0.0.1:8080/emergency/" + mode
    )
    try:
        request = Request(url, method=method)
        with urlopen(request, timeout=3) as response:
            payload = json.loads(response.read().decode("utf-8"))
        print("Emergency mode: " + payload["emergency_mode"])
        return 0
    except HTTPError as exc:
        details = exc.read().decode("utf-8", errors="replace").strip()
        print("Controller could not confirm the emergency mode change.")
        if details:
            print("Controller response: %s" % details)
        return 1
    except URLError as exc:
        print("Could not reach the controller REST API at 127.0.0.1:8080.")
        print("Start the Ryu controller first. Details: %s" % exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
