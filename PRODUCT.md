# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

The owner and other members of the household use NetPanel from a Windows PC.
Their primary need is quick access to search and saved websites, with local
network tools available in the same panel.

## Product Purpose

NetPanel is a local Windows web panel for quickly searching and opening common
websites while keeping network status, speed checks, news, currency rates, and
other household-PC utilities close at hand. Success means a household member
can reach a site quickly without losing access to the panel's remaining tools.

## Positioning

NetPanel combines browser-style search and bookmarks with Windows-local network
status and utilities in one locally served interface.

## Operating Context

The panel runs from `server.py` and is opened in a browser at
`http://127.0.0.1:8765`. It also supports a lightweight Wallpaper Engine mode.
Settings and selected local data are stored on the PC.

## Capabilities and Constraints

- Search engines and website bookmarks are configurable.
- Remaining sections include network status, speed history, currency rates,
  RSS news, and theme editing.
- The standalone DNS, devices, and connections tabs are being removed at the
  user's request; the status page's local-network area remains.
- Status graphs measure TCP connection time from this PC to a curated service
  list. They are local connectivity observations, not public outage reports or
  in-game latency; history is browser-local and lasts up to seven days.
- Service selection is user-controlled and stored in settings. Site favicons
  are loaded from each site's own origin with no referrer, with a text fallback.
- The Dota 2 section is a shortcut to the user-provided BattlePass guide, not a
  source of locally reproduced or live game statistics.
- The music player reads and controls only supported music sites through an
  optional Chrome/Edge extension; it cannot inspect unrelated browser tabs.
- Themes are user-configurable: presets, colors, background images, opacity,
  blur/glow, and optional custom CSS are all supported.
- Router, device, and command features depend on local configuration. The
  server binds to loopback by default; do not expose it to untrusted users.

## Brand Commitments

Keep the name NetPanel and its Russian-language interface. The user-provided
images are visual references for selectable neon and glass themes; the dark
forest is one optional preset, not a fixed visual identity or required theme.

## Evidence on Hand

- `README.md` documents the current features, local storage, and operating
  constraints.
- `static/index.html` contains the current interface and interactions.
- No verified live Dota 2 statistics source is configured.

## Product Principles

- Put search and saved sites first.
- Keep household-PC information and settings local.
- Preserve remaining utilities and saved data during visual changes.
- Show network and service status without overstating what a check proves.

## Accessibility & Inclusion
