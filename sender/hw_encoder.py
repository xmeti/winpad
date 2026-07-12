"""Swap aiortc's hardcoded software libx264 encoder for hardware h264_nvenc.

Milestone 0 measured DXGI capture holding a clean 60fps while the WebRTC
track only delivered ~30fps — the bottleneck was aiortc's built-in encoder,
which always creates a software `libx264` CodecContext with no public hook
to change that (see aiortc/codecs/h264.py:H264Encoder._encode_frame).

This machine has an NVIDIA GPU with a working h264_nvenc in its ffmpeg
build (measured ~4.6ms/frame at 1728x1080, i.e. ~200+ fps headroom), so we
monkeypatch the encoder's frame-encode method to use it instead. Falls back
to leaving the original (software) method in place if h264_nvenc doesn't
work on this machine — most other machines will need h264_qsv/h264_amf/
h264_mf tried the same way instead.
"""

import fractions
import logging

import av
import aiortc.codecs.h264 as h264_module

logger = logging.getLogger("hw_encoder")

NVENC_OPTIONS = {
    # Previous session pushed this to preset=p6 + multipass=fullres, which
    # turned out to be too slow once the virtual display grew to 2560x1440
    # (and now up to 2752x2064 -- ~54% more pixels again): NVENC preset
    # search time scales with both preset thoroughness and pixel count, and
    # p6/fullres started eating into the 16.6ms/frame budget at 60fps,
    # showing up as encode backlog -- i.e. exactly the "mouse feels heavy /
    # image looks worse" symptoms reported after that change (a frame that's
    # late is worse for both latency and perceived sharpness than a frame
    # encoded slightly less exhaustively). p4/ll measured ~4.1ms/frame at
    # 1920x1200 in earlier benchmarking -- comfortably real-time even scaled
    # up ~1.5x for the new resolution. "qres" multipass keeps a lightweight
    # quality-boosting two-pass (quarter-res first pass) without fullres's
    # much heavier second pass. tune stays "ll" (not "hq") to avoid the
    # B-frame reordering delay that comes with quality-first tunings -- the
    # gaming/low-latency priority still wins over tune choice.
    # This is the baseline used at 60fps and below. See _select_nvenc_options
    # for the 120fps variant -- the frame budget is roughly half (8.3ms vs
    # 16.6ms) at the *same* 2752x2064 pixel count, so the 60fps settings
    # can't just be reused as-is without risking the exact backlog regression
    # this comment is describing, just at a tighter margin.
    "preset": "p4",
    "tune": "ll",           # low-latency (not ultra) -- still no B-frame lookahead delay
    "rc": "vbr",
    "multipass": "qres",    # light two-pass (quarter-res first pass) -- cheap quality win
                             # without fullres's much larger per-frame cost
    "zerolatency": "1",
    # Screen-capture content is genuinely full-range RGB->YUV, but H.264
    # decoders default to assuming limited (16-235) range when the bitstream
    # doesn't say otherwise -- that mismatch raises blacks/compresses
    # highlights, i.e. exactly a "washed out, not ideal colors" look. Signal
    # the true range/primaries explicitly so Safari/VideoToolbox decodes
    # colors as encoded instead of guessing wrong.
    "color_range": "pc",
    "colorspace": "bt709",
    "color_primaries": "bt709",
    "color_trc": "bt709",
}


def _select_nvenc_options() -> dict:
    """Pick NVENC options for the codec context, adapted to the frame-rate
    ceiling server.py set via patch_h264_limits (h264_module.MAX_FRAME_RATE).

    At 2752x2064, p4+qres was only ever measured/validated against the 60fps
    (16.6ms/frame) budget. Reusing it unchanged at 120fps (8.3ms/frame -- half
    the budget, same pixel count) risks the identical encode-backlog "heavy
    screen" regression already root-caused once this session, just re-appearing
    at a tighter margin. So above 60fps: drop multipass entirely (its own
    quarter-res second pass is the single most expensive optional knob here),
    and step the preset down from p4 to p2 for extra headroom, trading a small
    amount of best-case sharpness for an encoder that reliably keeps up. A
    late frame at 120fps is worse for both latency and perceived quality than
    a frame encoded slightly less thoroughly -- same lesson as the p6/fullres
    regression, just applied preemptively instead of after the fact.
    """
    options = dict(NVENC_OPTIONS)
    if h264_module.MAX_FRAME_RATE > 60:
        options.pop("multipass", None)
        options["preset"] = "p2"
    return options


def _nvenc_encode_frame(self, frame, force_keyframe):
    if self.codec and (
        frame.width != self.codec.width
        or frame.height != self.codec.height
        or abs(self.target_bitrate - self.codec.bit_rate) / self.codec.bit_rate > 0.1
    ):
        self.buffer_data = b""
        self.buffer_pts = None
        self.codec = None

    if force_keyframe:
        frame.pict_type = av.video.frame.PictureType.I
    else:
        frame.pict_type = av.video.frame.PictureType.NONE

    if self.codec is None:
        self.codec = av.CodecContext.create("h264_nvenc", "w")
        self.codec.width = frame.width
        self.codec.height = frame.height
        self.codec.bit_rate = self.target_bitrate
        self.codec.pix_fmt = "yuv420p"
        self.codec.framerate = fractions.Fraction(h264_module.MAX_FRAME_RATE, 1)
        self.codec.time_base = fractions.Fraction(1, h264_module.MAX_FRAME_RATE)
        self.codec.options = _select_nvenc_options()
        # Baseline (the aiortc default this replaces) forces CAVLC and no
        # B-frames -- simplest/most compatible, but meaningfully less
        # efficient than CABAC entropy coding. Safari/VideoToolbox on iPad
        # decodes High profile in hardware fine, so there's no compatibility
        # reason to leave quality on the table here.
        self.codec.profile = "High"

    data_to_send = b""
    for package in self.codec.encode(frame):
        data_to_send += bytes(package)

    if data_to_send:
        yield from self._split_bitstream(data_to_send)


def _patch_sdp_profile_level_id(profile_level_id: str = "640034") -> None:
    """aiortc hardcodes Baseline profile-level-id (42001f / 42e01f) into the
    H.264 codec entries it advertises in SDP (aiortc/codecs/__init__.py,
    module-level `init_codecs()`), matching its default software libx264
    encoder which also hardcodes profile="Baseline" (see h264.py). Since
    _nvenc_encode_frame above switches the actual encoder to High profile,
    the advertised SDP parameters need to match reality, or the negotiated
    profile-level-id and the bitstream's actual SPS profile_idc disagree.

    640034 = High profile (0x64), level 5.2 (0x34) -- comfortably covers up
    to 4K@60 (2560x1440@60 needs only ~42% of level 5.2's MaxMBPS budget),
    leaving headroom for a higher-resolution virtual display later without
    needing to touch this again.

    Only called from the NVENC/High-profile path -- if hardware encoding
    isn't available and the software Baseline fallback stays in place, the
    SDP must keep saying Baseline too, so this must never run unconditionally.
    """
    from aiortc.codecs import CODECS

    patched = 0
    for params in CODECS.get("video", []):
        if params.mimeType.lower() == "video/h264" and "profile-level-id" in params.parameters:
            params.parameters["profile-level-id"] = profile_level_id
            patched += 1
    logger.info("Patched %d H.264 SDP entries to profile-level-id=%s", patched, profile_level_id)


def _nvenc_available() -> bool:
    # NVENC enforces a minimum encode resolution well above a tiny probe
    # frame (e.g. 64x64 fails with a misleading avcodec_open2 EINVAL that
    # looks like "no hardware encoder" but actually just means "too small").
    # Use a realistic size so the probe reflects real usage.
    try:
        codec = av.CodecContext.create("h264_nvenc", "w")
        codec.width = 1280
        codec.height = 720
        codec.pix_fmt = "yuv420p"
        frame = av.VideoFrame(width=1280, height=720, format="yuv420p")
        for plane in frame.planes:
            plane.update(bytes(plane.buffer_size))
        list(codec.encode(frame))
        return True
    except Exception as exc:
        logger.warning("h264_nvenc unavailable (%s)", exc)
        return False


def patch_hardware_encoder() -> bool:
    """Try to switch aiortc's H.264 encoder to NVENC.

    Returns True if the hardware path was applied, False if this machine
    can't do it and aiortc's original software libx264 path was left alone.
    """
    if not _nvenc_available():
        logger.warning("Falling back to software libx264 encode")
        return False

    h264_module.H264Encoder._encode_frame = _nvenc_encode_frame
    _patch_sdp_profile_level_id()
    logger.info("Hardware H.264 encoding enabled (h264_nvenc)")
    return True
