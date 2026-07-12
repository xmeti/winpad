"""Milestone 0 sender: DXGI capture -> WebRTC (H.264) -> iPad Safari.

Run: sender/.venv/Scripts/python.exe sender/server.py
Then open the printed URL in Safari on the iPad (same Wi-Fi network).
"""

import argparse
import io
import logging
from pathlib import Path

from aiohttp import web
from aiortc import RTCPeerConnection, RTCSessionDescription

import aiortc.codecs.h264 as h264_codec
import dxcam
import mdns_advertise
from capture_track import ScreenCaptureTrack, resolve_capture_target
from hw_encoder import patch_hardware_encoder
from net_utils import find_lan_ip

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("sender")

RECEIVER_DIR = None  # set in main()
pcs: set[RTCPeerConnection] = set()
capture_track: ScreenCaptureTrack | None = None


def patch_h264_limits(max_fps: int, max_bitrate: int) -> None:
    """aiortc hardcodes 30fps / 3Mbps as module-level constants in its H.264
    encoder with no public config API. We raise the ceiling here so our
    gaming/low-latency priority isn't silently capped by the library
    default. Must run before any RTCPeerConnection starts encoding."""
    h264_codec.MAX_FRAME_RATE = max_fps
    h264_codec.MAX_BITRATE = max_bitrate
    h264_codec.DEFAULT_BITRATE = min(max_bitrate, max(h264_codec.MIN_BITRATE, max_bitrate // 2))


async def index(request: web.Request) -> web.FileResponse:
    return web.FileResponse(RECEIVER_DIR / "index.html")


async def device_info(request: web.Request) -> web.Response:
    """Receiver reports the iPad's real panel resolution (CSS size *
    devicePixelRatio) on connect. Logged so the virtual display's resolution
    can eventually be set to an exact match (Milestone 2 goal) instead of the
    16:9 approximation (2560x1440) used for now -- see Instructions.md."""
    try:
        info = await request.json()
        logger.info(
            "iPad reports: %sx%s CSS px @ devicePixelRatio=%s -> native %sx%s px",
            info.get("cssWidth"), info.get("cssHeight"), info.get("dpr"),
            round(info.get("cssWidth", 0) * info.get("dpr", 1)),
            round(info.get("cssHeight", 0) * info.get("dpr", 1)),
        )
    except Exception:
        logger.warning("Malformed /device-info payload", exc_info=True)
    return web.Response(status=204)


async def offer(request: web.Request) -> web.Response:
    params = await request.json()
    offer_desc = RTCSessionDescription(sdp=params["sdp"], type=params["type"])

    pc = RTCPeerConnection()
    pcs.add(pc)

    @pc.on("connectionstatechange")
    async def on_connectionstatechange():
        logger.info("Connection state: %s", pc.connectionState)
        if pc.connectionState in ("failed", "closed"):
            pcs.discard(pc)
            await pc.close()

    pc.addTrack(capture_track)

    await pc.setRemoteDescription(offer_desc)
    answer = await pc.createAnswer()
    await pc.setLocalDescription(answer)

    return web.json_response(
        {"sdp": pc.localDescription.sdp, "type": pc.localDescription.type}
    )


async def on_shutdown(app: web.Application) -> None:
    for pc in list(pcs):
        await pc.close()
    pcs.clear()
    if capture_track is not None:
        capture_track.stop()
    mdns_advertise.stop()


def print_connection_banner(ip: str | None, port: int, mdns_ok: bool, mode: str) -> None:
    print(f"Mode: {mode.upper()}"
          + ("  (secondary/virtual display -> real second desktop space)" if mode == "extend"
             else "  (primary display -> shows what's already on your monitor)"))
    if ip is None:
        print("!! Could not auto-detect a LAN IP. Run `ipconfig` and find your")
        print("!! Wi-Fi adapter's IPv4 address manually, then browse to")
        print(f"!! http://<that-ip>:{port} on the iPad.")
        return

    url = f"http://{ip}:{port}"
    print("=" * 60)
    if mdns_ok:
        stable_url = f"http://{mdns_advertise.HOSTNAME}.local:{port}"
        print(f"Open this URL in Safari on the iPad (bookmark this one — it stays")
        print(f"valid even if this PC's IP changes later):")
        print(f"  {stable_url}")
        print(f"(fallback if that doesn't resolve: {url})")
    else:
        print(f"Open this URL in Safari on the iPad (same Wi-Fi network):")
        print(f"  {url}")
    print("=" * 60)
    try:
        import qrcode

        qr = qrcode.QRCode(border=1)
        qr.add_data(url)
        qr.make()
        buf = io.StringIO()
        qr.print_ascii(out=buf)
        print(buf.getvalue())
    except Exception as exc:  # pragma: no cover - QR is a convenience only
        logger.debug("QR code generation skipped: %s", exc)


def main() -> None:
    global RECEIVER_DIR, capture_track

    parser = argparse.ArgumentParser(description="WinPad sender")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--fps", type=int, default=60, help="capture/target frame rate")
    parser.add_argument("--max-height", type=int, default=2160,
                         help="downscale capture to this height if the display is taller. "
                              "Default 2160 covers the 2752x2064 iPad-Pro-13\"-native virtual "
                              "display mode with no downscale -- raise this only if a taller "
                              "custom resolution is added later, or the point of matching the "
                              "iPad's native pixels is silently defeated by a downscale here.")
    parser.add_argument("--max-bitrate", type=int, default=20_000_000,
                         help="H.264 target bitrate ceiling in bits/sec. 20Mbps is sized for "
                              "the 2752x2064 iPad Pro 13\" target specifically (~0.1 bit/pixel "
                              "at 60fps, comfortably high-quality for H.264 High profile at "
                              "this pixel count) -- intentionally not pushed higher, since a "
                              "13\" panel viewed at arm's length can't resolve the difference "
                              "and a lower ceiling means less encode/network/decode work for "
                              "the same visible sharpness. Raise it if targeting a larger "
                              "display later, lower it if Wi-Fi throughput can't sustain it.")
    parser.add_argument("--mode", choices=["mirror", "extend"], default="mirror",
                         help="mirror: capture the primary display (default, Milestone 0 behavior). "
                              "extend: capture the virtual display driver's monitor -- requires it to "
                              "already be active and set to 'Extend these displays' in Windows Settings.")
    args = parser.parse_args()

    patch_h264_limits(max_fps=args.fps, max_bitrate=args.max_bitrate)
    used_hw_encoder = patch_hardware_encoder()
    logger.info("Encoder: %s", "h264_nvenc (hardware)" if used_hw_encoder else "libx264 (software)")

    RECEIVER_DIR = Path(__file__).resolve().parent.parent / "receiver"
    if not (RECEIVER_DIR / "index.html").exists():
        raise SystemExit(f"Receiver page not found at {RECEIVER_DIR / 'index.html'}")

    logger.info("Detected displays:\n%s", dxcam.output_info().strip())
    try:
        device_idx, output_idx = resolve_capture_target(args.mode)
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from exc

    capture_track = ScreenCaptureTrack(
        target_fps=args.fps,
        max_height=args.max_height,
        device_idx=device_idx,
        output_idx=output_idx,
    )

    app = web.Application()
    app.on_shutdown.append(on_shutdown)
    app.router.add_get("/", index)
    app.router.add_post("/offer", offer)
    app.router.add_post("/device-info", device_info)

    ip = find_lan_ip()
    mdns_ok = mdns_advertise.start(ip, args.port) if ip else False
    print_connection_banner(ip, args.port, mdns_ok, args.mode)
    print("If the iPad can't connect: check Windows Firewall allows inbound on this")
    print(f"port for Private networks, and that no VPN is blocking LAN access.\n")

    web.run_app(app, host="0.0.0.0", port=args.port, print=None)


if __name__ == "__main__":
    main()
