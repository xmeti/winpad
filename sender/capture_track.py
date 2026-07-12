"""WebRTC video track backed by DXGI Desktop Duplication (via dxcam).

Milestone 0 mirrored the primary display only. Milestone 1 adds true
"extend" mode: capture from the virtual display driver's output instead of
the primary, once it's active and set to Extend in Windows Display settings.
"""

import asyncio
import logging
import re
import time

import dxcam
import win32api
from av import VideoFrame
from aiortc.mediastreams import VIDEO_CLOCK_RATE, VIDEO_TIME_BASE, VideoStreamTrack

from cursor_overlay import CursorOverlay

logger = logging.getLogger("capture_track")

_OUTPUT_LINE_RE = re.compile(
    r"Device\[(\d+)\] Output\[(\d+)\]: Res:\((\d+), (\d+)\) Rot:(\d+) Primary:(True|False)"
)


def list_dxcam_outputs() -> list[dict]:
    """Parse dxcam.output_info() -- its only public enumeration API returns
    a formatted string, not structured data -- into a list of records:
    [{device_idx, output_idx, width, height, rotation, primary}, ...]
    """
    outputs = []
    for m in _OUTPUT_LINE_RE.finditer(dxcam.output_info()):
        device_idx, output_idx, width, height, rot, primary = m.groups()
        outputs.append(
            {
                "device_idx": int(device_idx),
                "output_idx": int(output_idx),
                "width": int(width),
                "height": int(height),
                "rotation": int(rot),
                "primary": primary == "True",
            }
        )
    return outputs


def resolve_capture_target(mode: str) -> tuple[int, int | None]:
    """Pick (device_idx, output_idx) for dxcam.create() given --mode.

    mirror -> primary physical display (dxcam's own default when
              output_idx=None).
    extend -> first non-primary output found, i.e. the virtual display
              driver's monitor. Raises RuntimeError with a checklist if
              none exists yet (driver not active / not set to Extend).
    """
    if mode == "mirror":
        return 0, None

    outputs = list_dxcam_outputs()
    candidates = [o for o in outputs if not o["primary"]]
    if not candidates:
        raise RuntimeError(
            "extend mode requested but no secondary display was found. Checklist:\n"
            "  1. Windows Settings > System > Display should show 2 monitors.\n"
            "  2. The second one must be set to 'Extend these displays', not 'Duplicate'.\n"
            "  3. If Settings only shows 1 display, the virtual display driver isn't\n"
            "     active yet -- see Instructions.md's Milestone 1 / RESUME POINT section.\n"
            "Run with --mode mirror to use the primary display instead."
        )
    chosen = candidates[0]
    logger.info(
        "Extend mode target: Device[%d] Output[%d] %dx%d",
        chosen["device_idx"],
        chosen["output_idx"],
        chosen["width"],
        chosen["height"],
    )
    return chosen["device_idx"], chosen["output_idx"]


def _monitor_origin_for_size(width: int, height: int, want_primary: bool) -> tuple[int, int]:
    """Find a monitor's (left, top) in virtual-desktop coordinates via the
    win32 API (independent of dxcam), matched by resolution + primary flag.

    GetCursorInfo() (used by CursorOverlay) always returns cursor position
    in virtual-desktop coordinates -- i.e. relative to the primary display's
    origin, not the captured output's own origin. That's a no-op offset when
    capturing the primary (mirror mode), but capturing a secondary display
    (extend mode) needs the cursor position shifted back by that display's
    own top-left, or the overlay lands in the wrong place / off-frame.
    Falls back to (0, 0) if no confident match is found.
    """
    try:
        for handle, _hdc, _rect in win32api.EnumDisplayMonitors():
            info = win32api.GetMonitorInfo(handle)
            left, top, right, bottom = info["Monitor"]
            is_primary = bool(info["Flags"] & 1)
            if is_primary != want_primary:
                continue
            if (right - left, bottom - top) == (width, height):
                return left, top
    except Exception:
        logger.warning(
            "Could not determine monitor origin for cursor offset; using (0, 0)",
            exc_info=True,
        )
    return 0, 0


class ScreenCaptureTrack(VideoStreamTrack):
    def __init__(
        self,
        target_fps: int = 60,
        max_height: int = 1080,
        device_idx: int = 0,
        output_idx: int | None = None,
    ):
        super().__init__()
        self._target_fps = target_fps
        self._max_height = max_height
        self._device_idx = device_idx
        self._output_idx = output_idx
        self._start: float | None = None
        self._last_frame_array = None
        self._cursor_overlay = CursorOverlay()

        self._camera = dxcam.create(
            device_idx=device_idx, output_idx=output_idx, output_color="RGB"
        )
        self._camera.start(target_fps=target_fps, video_mode=True)

        # See _monitor_origin_for_size's docstring: mirror mode (output_idx
        # is None -> dxcam picks the primary) wants the primary monitor's
        # origin (normally (0, 0)); extend mode wants the secondary's.
        self._cursor_offset = _monitor_origin_for_size(
            self._camera.width, self._camera.height, want_primary=output_idx is None
        )
        logger.info(
            "Capture target: device=%d output=%s %dx%d, cursor offset=%s",
            device_idx,
            output_idx,
            self._camera.width,
            self._camera.height,
            self._cursor_offset,
        )

    def _restart_camera(self) -> None:
        try:
            self._camera.stop()
        except Exception:
            pass
        self._camera.start(target_fps=self._target_fps, video_mode=True)

    def _grab_frame(self):
        frame_array = self._camera.get_latest_frame()
        if frame_array is not None:
            # dxcam captures the raw desktop buffer only — the OS cursor is
            # a separate hardware overlay plane and never appears in it.
            # Composite it in ourselves so it isn't invisible in the stream.
            self._cursor_overlay.composite(frame_array, scale=1.0, offset=self._cursor_offset)
        return frame_array

    async def recv(self) -> VideoFrame:
        loop = asyncio.get_event_loop()
        # Runs off the event loop: get_latest_frame() blocks until dxcam's
        # capture thread hands over a new frame, and cursor compositing
        # makes a couple of GDI calls best kept off the async loop too.
        frame_array = await loop.run_in_executor(None, self._grab_frame)

        if frame_array is None:
            # dxcam returns None when its capture loop has stopped — this
            # happens e.g. if the workstation locked/slept, which makes
            # DXGI Desktop Duplication lose access. Recover instead of
            # crashing the whole RTP sender (which would go permanently
            # black — no more frames would ever be sent on this track).
            logger.warning("Capture returned no frame — restarting dxcam capture loop")
            await loop.run_in_executor(None, self._restart_camera)
            if self._last_frame_array is not None:
                frame_array = self._last_frame_array
            else:
                await asyncio.sleep(0.1)
                frame_array = await loop.run_in_executor(None, self._grab_frame)
                if frame_array is None:
                    raise RuntimeError("Screen capture unavailable (workstation locked?)")

        self._last_frame_array = frame_array

        if self._start is None:
            self._start = time.time()
        pts = int((time.time() - self._start) * VIDEO_CLOCK_RATE)

        video_frame = VideoFrame.from_ndarray(frame_array, format="rgb24")

        if video_frame.height > self._max_height:
            scale = self._max_height / video_frame.height
            target_w = int(video_frame.width * scale) & ~1  # even width for yuv420p
            target_h = self._max_height & ~1
            video_frame = video_frame.reformat(width=target_w, height=target_h)

        video_frame.pts = pts
        video_frame.time_base = VIDEO_TIME_BASE
        return video_frame

    def stop(self) -> None:
        super().stop()
        self._camera.stop()
