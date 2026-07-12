# WinPad — SEO Audit & Content Strategy

Scope: keyword research + on-page recommendations for the new landing page (`marketing/landing-page.html`) and the GitHub `README.md`, since no live WinPad site exists yet. Competitor data gathered via web search (July 2026).

## Executive Summary

WinPad is entering a real, actively-searched niche ("use iPad as a second monitor for Windows") with a genuinely differentiated angle — free forever, open source, self-hosted, native-resolution/120Hz, no MFi/USB dependency — against a field of mostly paid, closed-source competitors. Biggest strength: the README already reads like a landing page (strong hero copy, FAQ, comparison-ready framing). Top 3 priorities: (1) ship a dedicated landing page with proper meta tags/structured data since GitHub READMEs don't get indexed the same way as a real page, (2) explicitly target "free"/"open source"/"self-hosted" modifiers against Duet Display and Astropad in on-page copy — this is WinPad's clearest wedge, (3) publish at least one comparison-style piece ("WinPad vs Duet Display vs spacedesk") since that content type is what currently ranks for this query space. Overall assessment: **strong foundation, needs a real page + comparison content to compete**.

## Competitive Landscape (from live search, July 2026)

| Competitor | Model | Platform | Notes |
|---|---|---|---|
| Duet Display | Paid/subscription | Win/Mac | Closed-source, USB+WiFi, the incumbent brand name people search for |
| Astropad Studio | Paid | Win/Mac | Targets artists/Pencil users, not gamers |
| Luna Display | Paid (dongle) | Win/Mac | Hardware dongle required |
| spacedesk | Free | Windows | Closest free competitor — true extend mode, but closed-source, no native iPad-resolution tuning, no 120Hz/NVENC story |
| Splashtop Wired XDisplay | Paid | Win/Mac | USB-wired only |
| Deskreen | Free/open source | Cross-platform | Browser-based like WinPad, but general-purpose (not iPad/gaming tuned, no NVENC/low-latency focus) |
| iDisplay | Paid | Win/Mac | USB or WiFi |
| Sidecar | Free (built-in) | **Mac only** | Not a competitor for Windows searches, but shows up in "ipad second monitor" results — worth excluding via copy that says "for Windows" early |

**WinPad's open lane:** free **and** open-source **and** Windows-native NVENC low-latency **and** iPad-exact-resolution/120Hz. spacedesk and Deskreen are the only other free options, and neither claims the gaming-grade latency or native-resolution angle. This is the comparison content gap to fill first.

## Keyword Opportunity Table

| Keyword | Est. Difficulty | Opportunity | Intent | Recommended Content |
|---|---|---|---|---|
| use ipad as second monitor windows | Moderate | High | Informational/Transactional | Landing page H1 + hero |
| duet display alternative free | Easy–Moderate | High | Commercial | Comparison page/section |
| astropad alternative windows | Easy | Medium | Commercial | Comparison section |
| free ipad second monitor app | Moderate | High | Transactional | Landing page hero + FAQ |
| open source duet display alternative | Easy | High | Commercial | Landing page + README (already used) |
| ipad as monitor for pc gaming | Moderate | High | Transactional | Dedicated section — this is WinPad's real differentiator |
| wireless second monitor ipad no lag | Moderate | Medium | Informational | Latency section (30–60ms claim) |
| spacedesk alternative | Easy | Medium | Commercial | Comparison table |
| ipad pro 13 second monitor resolution | Easy | Medium | Informational | Supported-models table (already in README) |
| self hosted screen share ipad | Easy | Low–Medium | Informational | "Why WinPad exists" section |
| ipad extended display windows free | Moderate | High | Transactional | Title tag candidate |
| nvenc screen capture low latency | Easy | Low | Informational/technical | How-it-works section, dev/enthusiast audience |
| ipad as monitor without app store | Easy | Low | Informational | FAQ ("no app to install") |
| best free duet display alternative 2026 | Moderate | High | Commercial | Comparison content, dated for freshness |
| webrtc screen mirroring safari | Easy | Low | Technical | How-it-works, backlink bait for dev audiences (HN/Reddit) |
| virtual display driver ipad windows | Easy | Low–Medium | Technical | Requirements section |
| ipad 120hz second monitor | Easy | Medium | Informational | ProMotion callout — few competitors mention refresh rate at all |
| turn ipad into monitor mac alternative windows | Moderate | Medium | Navigational | Clarify "Windows-only" early to avoid bounce from Mac searchers |
| duet display vs winpad | Low (branded, growing) | Medium | Commercial | Comparison page, once WinPad has some inbound links/searches |
| gaming second monitor ipad wireless | Moderate | High | Transactional | Hero + gaming section (README already leads with this) |
| ipad as monitor windows 11 | Easy | Medium | Transactional | Requirements/FAQ, OS-version specificity |

## On-Page Issues (current README, and requirements for the new landing page)

| Page | Issue | Severity | Fix |
|---|---|---|---|
| README.md | No dedicated `<title>`/meta description — GitHub READMEs aren't optimized for search snippets | High | Ship `marketing/landing-page.html` with real `<title>`, meta description, OG tags |
| README.md | No structured data | Medium | Add `SoftwareApplication` JSON-LD to the landing page |
| README.md | H1 is just "WinPad" — doesn't carry a keyword | Low | Landing page H1: "Use Your iPad as a Free Wireless Second Monitor for Windows" |
| (new) landing page | Doesn't exist yet | Critical | Built this session — see `marketing/landing-page.html` |
| (new) landing page | No comparison-to-competitors content | High | Add a "WinPad vs the alternatives" table (drafted below) |
| GitHub repo | No topics/description set yet (repo not created) | High | Set both on repo creation — see publish script |

## Content Gap Recommendations

1. **"WinPad vs Duet Display vs spacedesk vs Astropad" comparison table/page** — Priority: High. Effort: quick win (fits directly into the landing page, table already drafted above). This is the single highest-leverage piece since every competitor's own SEO content funnels searchers into exactly this comparison.
2. **A short "How it works" technical post** (WebRTC + NVENC + DXGI) aimed at HN/Reddit's dev audience — Priority: Medium. Effort: quick win, most of the copy already exists in the README's "How it works" section.
3. **Gaming-specific angle** ("free wireless second monitor for PC gaming setups") — Priority: High, since it's WinPad's actual origin story and most competitors don't target gamers at all. Effort: quick win.

## Technical SEO Checklist (for the landing page being built this session)

| Check | Status | Details |
|---|---|---|
| Title tag (50–60 chars, keyword-front-loaded) | Pass | Set in landing page |
| Meta description (150–160 chars, has CTA) | Pass | Set in landing page |
| Single H1 with primary keyword | Pass | "Use your iPad as a free wireless second monitor for Windows" |
| Structured data (SoftwareApplication) | Pass | JSON-LD included |
| OpenGraph / Twitter card tags | Pass | Included for social share previews |
| Mobile-responsive | Pass | Single-column fluid layout, no fixed widths |
| Alt text on images | Warning | No screenshots/GIFs included yet — add once available, with descriptive alt text |
| HTTPS | Depends on host | GitHub Pages serves HTTPS by default — recommended host |
| Canonical URL | Warning | Set once the page has a final hosted URL |

## Prioritized Action Plan

**Quick wins (this week):**
- Publish `marketing/landing-page.html` (done this session) to GitHub Pages once the repo exists.
- Set the GitHub repo description + topics on creation (handled by the publish script).
- Add the competitor comparison table to the landing page (included).

**Strategic investments (this quarter):**
- Record a 15–30s screen-capture GIF of Extend mode in action — every top-ranking competitor page has one, WinPad currently has none, and it's the single biggest visual trust signal for a "does this actually work" query.
- Publish a real "WinPad vs Duet Display" comparison as its own page/post once there's enough traffic to justify a second URL — start consolidated on the landing page for now.
- After a few weeks of GitHub stars/traffic, revisit keyword rankings for the branded terms ("winpad ipad monitor") to see if the open-source angle is picking up backlinks from HN/Reddit threads.
