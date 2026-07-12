"""Advertise the sender on the LAN via mDNS/Bonjour at a stable hostname.

DHCP can hand this PC a different IP over time, which would silently break
a bookmarked http://<ip>:port link on the iPad. Publishing an mDNS record
for winpad.local lets Safari (iOS/iPadOS ship a Bonjour resolver)
keep resolving the same hostname regardless of the underlying IP -- so the
iPad's home-screen bookmark stays valid across DHCP renewals/reboots.

Best-effort only: some networks block multicast (see the VPN/AP-isolation
notes in Instructions.md), so callers should always keep showing the plain
IP:port as a fallback rather than depending on this working.
"""

import logging
import socket

from zeroconf import Zeroconf, ServiceInfo

logger = logging.getLogger("mdns_advertise")

HOSTNAME = "winpad"

_zeroconf: Zeroconf | None = None
_service_info: ServiceInfo | None = None


def start(ip: str, port: int) -> bool:
    global _zeroconf, _service_info
    try:
        _zeroconf = Zeroconf()
        _service_info = ServiceInfo(
            type_="_http._tcp.local.",
            name="WinPad Sender._http._tcp.local.",
            addresses=[socket.inet_aton(ip)],
            port=port,
            server=f"{HOSTNAME}.local.",
        )
        _zeroconf.register_service(_service_info)
        logger.info("mDNS: advertising as %s.local", HOSTNAME)
        return True
    except Exception as exc:
        logger.warning("mDNS advertisement failed (%s) — IP:port link still works", exc)
        _zeroconf = None
        _service_info = None
        return False


def stop() -> None:
    global _zeroconf, _service_info
    if _zeroconf and _service_info:
        try:
            _zeroconf.unregister_service(_service_info)
            _zeroconf.close()
        except Exception:
            pass
    _zeroconf = None
    _service_info = None
