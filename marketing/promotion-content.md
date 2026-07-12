# WinPad — Launch Promotion Content

Ready-to-post copy for each channel. Fill in the bracketed `[repo link]` / `[GIF link]` once the GitHub repo + release are live (see `publish-to-github.ps1`). A short screen-capture GIF of Extend mode is the single highest-impact thing to add before posting anywhere — every comment section on this topic asks "does it actually work, show me."

---

## Show HN (news.ycombinator.com)

**Title:**
Show HN: WinPad – free, open-source way to use an iPad as a second monitor for Windows

**Body:**
I built this because Duet Display and Astropad are subscription/paid, closed-source, and built around USB — and getting proper USB accessory support on iPadOS requires Apple's MFi licensing, which isn't available to an independent project. So WinPad runs entirely over Wi-Fi: a small Windows sender captures the screen, hardware-encodes it with NVENC, and streams it over WebRTC straight into Safari — no app to install on the iPad, just a URL added to the Home Screen.

Some specifics:
- ~30-60ms glass-to-glass latency on a normal home Wi-Fi network (hardware H.264 encode on the PC, hardware decode via VideoToolbox on the iPad)
- True Extend mode via a virtual display driver — not just mirroring
- Native resolution + refresh rate profiles for every current iPad, up to 120Hz on the ProMotion models
- MIT licensed, free forever, self-hosted — no account, no server, nothing that could start charging later

Built and tested on an NVIDIA GPU; other GPUs fall back to software encoding at a latency/quality cost. Windows-only for now — the capture/virtual-display path is Windows-specific (DXGI + a virtual display driver), so a real cross-platform sender would need per-OS work. The receiver side isn't iPad-only either — it's a plain WebRTC web page, so Android tablets (Galaxy Tab and others) work well too, just without the per-model native-resolution profiles iPad gets.

This is v1.0.0, the first public release. It's had real testing on the hardware/network path above but not every GPU/tablet/driver combination — bug reports with your GPU/device and logs are genuinely useful and will get fixed in the next update.

Source + downloads (installer or portable zip): [repo link]

Happy to answer questions about the WebRTC signaling setup, the NVENC tuning, or the MFi constraint that shaped the whole architecture.

---

## Reddit — r/pcgaming or r/buildapc (gaming angle)

**Title:** Made a free, open-source tool to use an iPad as a wireless second monitor for gaming setups (Windows, NVENC, ~30-60ms latency)

**Body:**
Wanted an extra monitor for my gaming PC without buying one, and the existing iPad-as-monitor apps (Duet Display, Astropad) are all paid/subscription and closed source. Built WinPad instead — it's free, MIT licensed, and self-hosted.

How it works: a Windows sender captures your screen, hardware-encodes it with your GPU's NVENC, and streams it over WebRTC directly into Safari on the iPad — no app install, just a bookmark. Extend mode gives you a real second desktop (via a virtual display driver), at your iPad's native resolution, up to 120Hz on the Pro models.

Latency's around 30-60ms glass-to-glass on a normal home network, which has been fine for things like Discord/browser/monitoring on the second screen while gaming on the main one — not claiming it replaces a real monitor for anything twitchy, but for a free second display it's been solid.

Needs an NVIDIA GPU for the hardware encode path (software fallback exists but costs latency). Windows 10/11, Python 3.11+, works with any iPad on the same Wi-Fi network — and since the receiver is just a WebRTC web page, it works well on Android tablets (Galaxy Tab and others) too, not just iPad.

This is v1.0.0, the first public release — well-tested on the exact hardware path I built it on, not against every GPU/tablet combo yet. If you hit an error, open an issue with your GPU/device and I'll fix it in the next update.

Download / source: [repo link]

Open to feedback, especially from anyone running a different GPU/driver combo than mine — the README has a spot for reporting what does/doesn't work.

---

## Reddit — r/opensource or r/selfhosted (angle: self-hosted, no subscription)

**Title:** WinPad — self-hosted, open-source alternative to Duet Display / Astropad for using an iPad as a Windows monitor

**Body:**
Paid/closed-source iPad-as-monitor tools (Duet Display, Astropad, Luna Display) all require either a subscription or a hardware dongle. WinPad is the free, self-hosted alternative — MIT licensed, runs entirely on your own PC and LAN, no account or server dependency of any kind.

Technical notes for this sub specifically: it's a small aiohttp + aiortc (WebRTC) Python service on the Windows side, DXGI Desktop Duplication for capture, NVENC for hardware encoding, and mDNS for auto-discovery (`winpad.local`) so it survives DHCP changes. The iPad side is just a static page — no native app, since real USB accessory support on iPadOS requires Apple's MFi program, which isn't available to independent projects.

No auth by default (LAN-trust model, documented clearly in the README's security section) — deliberate trade-off for a same-home tool, not an oversight.

Repo: [repo link]

---

## Twitter / X — launch thread (4 posts)

**1/**
Built WinPad: a free, open-source way to use your iPad as a wireless second monitor for Windows. No subscription, no account, self-hosted. 🧵

**2/**
Why: Duet Display and Astropad are great but paid/closed-source, and proper USB support on iPadOS needs Apple's MFi license — not available to an indie project. So WinPad runs entirely over Wi-Fi: WebRTC + hardware H.264 (NVENC), straight into Safari. No app to install.

**3/**
~30-60ms glass-to-glass latency on normal home Wi-Fi. True Extend mode (real second desktop, not mirroring) via a virtual display driver, at your iPad's native resolution — up to 120Hz on the Pro models. Built for gaming setups where latency actually matters.

**4/**
MIT licensed, free forever. Installer or portable zip, Windows 10/11 + NVIDIA GPU. Works with Android tablets too, not just iPad. This is v1.0.0 — found a bug? Open an issue with your GPU/device, it'll get fixed. Source + downloads: [repo link]

---

## LinkedIn — single post

Shipped a side project: **WinPad**, a free and open-source way to turn an iPad into a wireless second monitor for Windows.

The commercial options in this space (Duet Display, Astropad, Luna Display) are solid products, but they're all subscription-based or require a hardware dongle, and none are open source. I wanted a self-hosted alternative with no recurring cost and no account — so I built one.

Under the hood: a lightweight Python service on Windows (aiohttp + aiortc for WebRTC signaling/transport), DXGI Desktop Duplication for screen capture, and hardware H.264 encoding via NVENC — streamed directly into Safari on the iPad, which needs nothing installed. The result is roughly 30-60ms of glass-to-glass latency on a normal home network, with true Extend-mode support (a real second desktop via a virtual display driver) at each iPad model's native resolution, up to 120Hz on the ProMotion panels.

It's MIT licensed and free forever — built it originally to get an extra monitor for a gaming setup without buying hardware, and it turned out useful for general desktop work too. The receiver is a plain WebRTC page, so it works well on Android tablets (Galaxy Tab and others) as well as iPad.

This is v1.0.0, the first public release — well-tested on the hardware I built it on, less so across every GPU/tablet combination. Bug reports are welcome and will be addressed in the next update.

Source + downloads: [repo link]

#opensource #python #webrtc #windows

---

## Blog post — long form (`marketing/blog-post.md` draft, optional standalone publish)

### Title: Why I Built a Free, Open-Source Alternative to Duet Display

[Full expansion of the "Why WinPad exists" section from the README — the MFi/Xcode constraint story, the architecture decision to go WebRTC-over-Wi-Fi instead of USB, and the latency/quality tuning journey (NVENC preset selection, color range fix, native-resolution work). The README's "Why WinPad exists," "How it works," and FAQ sections already contain all the raw material for this — reuse directly rather than rewriting, just expand each into full paragraphs with more narrative connective tissue for a blog audience rather than a README's scannable format.]

---

## Posting notes

- No Twitter/X, LinkedIn, or Reddit account is connected in this session, so none of the above can be auto-posted — copy/paste manually, or say the word and it can be posted through your browser (Claude in Chrome) if you're already logged in on this machine, with your confirmation before each post goes live.
- Show HN and the gaming-subreddit post are the two highest-leverage placements for this specific audience (developers + PC gamers) — post those first, once a real GIF exists.
- Don't post the exact same title/body across Reddit and HN simultaneously — cross-posting identical text same-day reads as spam to both communities' regulars. Space them out by at least a day.
