"""Find the sender's LAN IP, deliberately skipping VPN/virtual adapters.

VPN clients add tunnel adapters (TAP/TUN/PPP/WireGuard/etc.) that can shadow
the real Wi-Fi adapter. We want the physical Wi-Fi interface's IP so the
iPad (on the same Wi-Fi network) can actually reach us, regardless of
whatever a VPN is doing to the default route.
"""

import ipaddress

import psutil

_VPN_NAME_HINTS = (
    "vpn", "tap", "tun", "wireguard", "wg", "ppp", "nord", "expressvpn",
    "surfshark", "proton", "mullvad", "tailscale", "zerotier", "hamachi",
    "cisco", "openvpn", "wintun", "loopback", "virtualbox", "vmware",
    "hyper-v", "bluetooth",
)
_WIFI_NAME_HINTS = ("wi-fi", "wifi", "wireless", "wlan")


def _is_private_ipv4(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return addr.version == 4 and addr.is_private and not addr.is_loopback


def find_lan_ip() -> str | None:
    """Best-effort LAN IPv4 address, preferring an adapter named like Wi-Fi
    and excluding anything that looks like a VPN/virtual adapter."""
    addrs_by_iface = psutil.net_if_addrs()

    candidates: list[tuple[int, str]] = []  # (priority, ip) — lower is better
    for iface_name, addrs in addrs_by_iface.items():
        lower_name = iface_name.lower()
        looks_vpn = any(hint in lower_name for hint in _VPN_NAME_HINTS)
        looks_wifi = any(hint in lower_name for hint in _WIFI_NAME_HINTS)

        for addr in addrs:
            if addr.family.name != "AF_INET":
                continue
            if not _is_private_ipv4(addr.address):
                continue
            if looks_vpn:
                continue
            priority = 0 if looks_wifi else 1
            candidates.append((priority, addr.address))

    if not candidates:
        return None
    candidates.sort(key=lambda pair: pair[0])
    return candidates[0][1]
