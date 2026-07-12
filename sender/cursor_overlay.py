"""Composite the Windows mouse cursor onto captured frames.

DXGI Desktop Duplication (and dxcam on top of it) does NOT include the
hardware cursor in captured frames -- Windows renders it as a separate
overlay plane for performance, so it's invisible in a raw capture. This
fetches the cursor's current shape/position via GDI and draws it in.

Windows has two cursor formats and they need different handling:

- Modern color cursors (most of the default arrow/pointer set) carry a
  real 32bpp color+alpha bitmap (`hbmColor` is non-null) -- recovered here
  with a dual-background (black+white) render, which correctly extracts
  alpha even though DrawIcon itself doesn't expose it directly.
- Classic monochrome cursors (notably the text I-beam) have `hbmColor ==
  NULL` and are defined purely by a 1bpp AND+XOR mask pair. These are
  *designed* to invert whatever is beneath them so they stay visible on
  any background -- rendering them against a fixed backdrop (as the
  dual-background trick does) produces a flat black blob instead of that
  invert effect, which is exactly the "cursor is black and wrong over
  text" bug: the I-beam is a mono cursor. Handled here by unpacking the
  AND/XOR bitmap directly and inverting the destination pixels in place
  for the XOR-only region at composite time.

The cursor shape is only re-decoded when the cursor handle changes (e.g.
arrow -> I-beam), which is rare; every frame just repositions/recomposites
the cached shape, so the GDI/bit-unpacking cost stays off the hot path.
"""

import numpy as np
import win32api
import win32con
import win32gui
import win32ui


class _AlphaCursor:
    """Modern color+alpha cursor: straightforward alpha-blend layer."""

    __slots__ = ("rgba",)

    def __init__(self, rgba: np.ndarray):
        self.rgba = rgba  # HxWx4 uint8


class _MonoCursor:
    """Classic 1bpp AND+XOR cursor: transparent / black / white / invert."""

    __slots__ = ("and_mask", "xor_mask")

    def __init__(self, and_mask: np.ndarray, xor_mask: np.ndarray):
        self.and_mask = and_mask  # HxW bool
        self.xor_mask = xor_mask  # HxW bool


class CursorOverlay:
    def __init__(self):
        self._cached_hcursor = None
        self._cached_shape = None  # _AlphaCursor | _MonoCursor | None
        self._cached_hotspot = (0, 0)

    def _render_alpha_cursor(self, hcursor, w, h):
        hdc_screen = win32gui.GetDC(0)
        hdc = win32ui.CreateDCFromHandle(hdc_screen)
        hdc_mem = hdc.CreateCompatibleDC()
        hbmp = win32ui.CreateBitmap()
        hbmp.CreateCompatibleBitmap(hdc, w, h)
        hdc_mem.SelectObject(hbmp)

        def render_on(colorref):
            hdc_mem.FillSolidRect((0, 0, w, h), colorref)
            hdc_mem.DrawIcon((0, 0), hcursor)
            bmpstr = hbmp.GetBitmapBits(True)
            arr = np.frombuffer(bmpstr, dtype=np.uint8).reshape((h, w, 4))
            return arr[:, :, [2, 1, 0]].astype(np.int16)  # BGRA -> RGB

        # Render against black and white backgrounds to recover true alpha
        # and color (the "difference matte" trick) -- a single-background
        # render can't distinguish "opaque black pixel" from "transparent".
        black = render_on(0x000000)
        white = render_on(0xFFFFFF)

        alpha = 255 - (white - black).mean(axis=2)
        alpha = np.clip(alpha, 0, 255)
        safe_alpha = np.maximum(alpha, 1)[..., None]
        rgb = np.clip(black * 255 // safe_alpha, 0, 255).astype(np.uint8)
        rgba = np.dstack([rgb, alpha.astype(np.uint8)])

        hdc_mem.DeleteDC()
        hdc.DeleteDC()
        win32gui.ReleaseDC(0, hdc_screen)
        win32gui.DeleteObject(hbmp.GetHandle())

        return _AlphaCursor(rgba)

    def _render_mono_cursor(self, hbmMask, w, h):
        mask_bmp = win32ui.CreateBitmapFromHandle(hbmMask)
        info = mask_bmp.GetInfo()
        stride = info["bmWidthBytes"]
        total_h = info["bmHeight"]  # AND mask + XOR mask stacked, so 2*h
        raw = mask_bmp.GetBitmapBits(True)
        arr = np.frombuffer(raw, dtype=np.uint8).reshape(total_h, stride)
        bits = np.unpackbits(arr, axis=1, bitorder="big")[:, :w].astype(bool)

        half = total_h // 2
        and_mask = bits[:half]
        xor_mask = bits[half : half + half]
        if and_mask.shape[0] != h:
            # Some drivers report a mask taller than 2x the nominal cursor
            # size; fall back to a no-op (fully transparent) rather than
            # guessing at a layout we don't recognize.
            and_mask = np.ones((h, w), dtype=bool)
            xor_mask = np.zeros((h, w), dtype=bool)

        return _MonoCursor(and_mask, xor_mask)

    def _render_cursor(self, hcursor):
        icon_info = win32gui.GetIconInfo(hcursor)
        fIcon, xHotspot, yHotspot, hbmMask, hbmColor = icon_info
        w = win32api.GetSystemMetrics(win32con.SM_CXCURSOR)
        h = win32api.GetSystemMetrics(win32con.SM_CYCURSOR)

        try:
            if hbmColor:
                shape = self._render_alpha_cursor(hcursor, w, h)
            else:
                shape = self._render_mono_cursor(hbmMask, w, h)
        finally:
            if hbmMask:
                win32gui.DeleteObject(hbmMask)
            if hbmColor:
                win32gui.DeleteObject(hbmColor)

        return shape, (xHotspot, yHotspot)

    def composite(self, frame: np.ndarray, scale: float = 1.0, offset: tuple[int, int] = (0, 0)) -> None:
        """Draw the current cursor onto `frame` (HxWx3 RGB, uint8) in place.

        `scale`/`offset` map desktop coordinates (from GetCursorPos) onto
        the frame's own pixel grid, for when the frame has been captured
        from a region or downscaled from the native desktop resolution.
        """
        try:
            flags, hcursor, (cx, cy) = win32gui.GetCursorInfo()
        except Exception:
            return
        if hcursor == 0 or not (flags & win32con.CURSOR_SHOWING):
            return

        if hcursor != self._cached_hcursor:
            try:
                self._cached_shape, self._cached_hotspot = self._render_cursor(hcursor)
                self._cached_hcursor = hcursor
            except Exception:
                return

        shape = self._cached_shape
        if shape is None:
            return

        def scaled_bool(mask: np.ndarray) -> np.ndarray:
            if scale == 1.0:
                return mask
            mh, mw = mask.shape
            new_w = max(1, int(round(mw * scale)))
            new_h = max(1, int(round(mh * scale)))
            idx_x = np.clip((np.arange(new_w) / scale).astype(int), 0, mw - 1)
            idx_y = np.clip((np.arange(new_h) / scale).astype(int), 0, mh - 1)
            return mask[idx_y][:, idx_x]

        ox, oy = offset
        hx, hy = self._cached_hotspot
        x = int(round((cx - ox - hx) * scale))
        y = int(round((cy - oy - hy) * scale))
        fh, fw = frame.shape[:2]

        if isinstance(shape, _MonoCursor):
            and_mask = scaled_bool(shape.and_mask)
            xor_mask = scaled_bool(shape.xor_mask)
            ch, cw = and_mask.shape

            x0, y0 = max(x, 0), max(y, 0)
            x1, y1 = min(x + cw, fw), min(y + ch, fh)
            if x1 <= x0 or y1 <= y0:
                return
            sx0, sy0 = x0 - x, y0 - y
            and_region = and_mask[sy0 : sy0 + (y1 - y0), sx0 : sx0 + (x1 - x0)]
            xor_region = xor_mask[sy0 : sy0 + (y1 - y0), sx0 : sx0 + (x1 - x0)]

            dst = frame[y0:y1, x0:x1, :]
            black_px = ~and_region & ~xor_region
            white_px = ~and_region & xor_region
            invert_px = and_region & xor_region

            dst[black_px] = 0
            dst[white_px] = 255
            dst[invert_px] = 255 - dst[invert_px]
            return

        # _AlphaCursor
        cursor_img = shape.rgba
        ch, cw = cursor_img.shape[:2]
        if scale != 1.0:
            new_w = max(1, int(round(cw * scale)))
            new_h = max(1, int(round(ch * scale)))
            idx_x = np.clip((np.arange(new_w) / scale).astype(int), 0, cw - 1)
            idx_y = np.clip((np.arange(new_h) / scale).astype(int), 0, ch - 1)
            cursor_img = cursor_img[idx_y][:, idx_x]
            ch, cw = new_h, new_w

        x0, y0 = max(x, 0), max(y, 0)
        x1, y1 = min(x + cw, fw), min(y + ch, fh)
        if x1 <= x0 or y1 <= y0:
            return

        src_x0, src_y0 = x0 - x, y0 - y
        src = cursor_img[src_y0 : src_y0 + (y1 - y0), src_x0 : src_x0 + (x1 - x0)]
        alpha = src[:, :, 3:4].astype(np.float32) / 255.0
        dst = frame[y0:y1, x0:x1, :].astype(np.float32)
        blended = src[:, :, :3].astype(np.float32) * alpha + dst * (1 - alpha)
        frame[y0:y1, x0:x1, :] = blended.astype(np.uint8)
