---
name: NetPanel
description: A quick-access household panel with user-controlled visual themes.
colors:
  crimson: "#ef4355"
  leaf-red: "#d52d49"
  forest-burgundy: "#35131d"
  canvas: "#08090f"
  surface: "rgba(15, 14, 21, 0.9)"
  text: "#f7f1f2"
  muted: "#c4afb4"
  border: "rgba(255, 167, 177, 0.2)"
  success: "#6ed49b"
  warning: "#ffd06f"
  error: "#ff5969"
  neon-magenta: "#ff2bd6"
  glass-cyan: "#54e6f4"
  neon-mint: "#27f2a4"
  night-blue: "#0078d4"
  vk-blue: "#5181b8"
  success-green: "#3ddc84"
  sunset-orange: "#ff7a45"
  mint: "#14b8a6"
  light-blue: "#0067c0"
  black: "#000000"
  white: "#ffffff"
  dark-text: "#1a1a1a"
  glass-border: "rgba(84, 230, 244, 0.42)"
  glass-violet: "rgba(108, 96, 255, 0.2)"
  glass-purple-border: "rgba(187, 121, 255, 0.45)"
  neon-mint-border: "rgba(39, 242, 164, 0.48)"
  neon-red-glow: "rgba(255, 60, 78, 0.15)"
  neon-mint-glow: "rgba(39, 242, 164, 0.18)"
  deep-shadow: "rgba(0, 0, 0, 0.22)"
typography:
  display:
    fontFamily: '"Segoe UI", sans-serif'
    fontSize: "clamp(25px, 4vw, 38px)"
    fontWeight: 700
    lineHeight: 1.12
  body:
    fontFamily: '"Segoe UI", sans-serif'
    fontSize: "14px"
    lineHeight: 1.5
  label:
    fontFamily: '"Segoe UI", sans-serif'
    fontSize: "0.92em"
    fontWeight: 600
rounded:
  compact: "8px"
  control: "10px"
  navigation: "14px"
  card: "18px"
  glass: "22px"
  pill: "999px"
spacing:
  compact: "4px"
  small: "8px"
  medium: "12px"
  large: "16px"
components:
  button-primary:
    backgroundColor: "{colors.crimson}"
    textColor: "#ffffff"
    rounded: "{rounded.pill}"
    padding: "0 20px"
    height: "42px"
  card:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text}"
    rounded: "{rounded.card}"
    padding: "16px"
  search-field:
    backgroundColor: "rgba(10, 10, 16, 0.9)"
    textColor: "{colors.text}"
    rounded: "{rounded.pill}"
    padding: "7px"
---

# Design System: NetPanel

## Overview

**Creative North Star: "The Adaptive Canvas"**

NetPanel is a practical household dashboard whose owner can change the visual world without changing the product. Search and saved sites stay familiar and readable while colors, background art, card opacity, glass blur, glow, and custom CSS let the user move between the forest default, neon, and liquid-glass looks.

The supplied images are style references, not fixed branding or assets to reproduce. `static/forest.svg` is the original artwork for one optional preset. Keep controls and status text legible in every theme, including custom user themes.

**Key Characteristics:**
- Search and saved sites lead the visual hierarchy in every preset.
- The user can customize themes and backgrounds, or add CSS locally.
- Presets demonstrate distinct moods; none is mandatory.

## Colors

The default preset uses near-black forest shadows and crimson. Additional presets demonstrate neon magenta, mint, cyan, and violet; custom themes may replace these values.

### Primary
- **Signal Crimson** (`#ef4355`): Search action, selected secondary controls, and key interactive states.
- **Foliage Red** (`#d52d49`): Decorative leaves and background artwork; not a substitute for action color.

### Neutral
- **Forest Burgundy** (`#35131d`): Deep color in the ambient page background.
- **Night Canvas** (`#08090f`): Darkest page and control base.
- **Smoked Surface** (`rgba(15, 14, 21, 0.9)`): Main content cards.
- **Soft Ivory** (`#f7f1f2`): Primary text.
- **Muted Rose** (`#c4afb4`): Supporting text and unselected navigation.
- **Rose Border** (`rgba(255, 167, 177, 0.2)`): Subtle surface outlines.
- **Success** (`#6ed49b`), **Warning** (`#ffd06f`), **Error** (`#ff5969`): Status feedback.

### Named Rules
**The User-Owned Palette Rule.** Keep the default palette useful, but never treat it as the only supported palette. All content must remain readable after user changes.

## Typography

**Display Font:** Segoe UI (with sans-serif fallback)

**Body Font:** Segoe UI (with sans-serif fallback)

**Label/Mono Font:** Consolas, monospace only for data that benefits from fixed-width alignment.

**Character:** Familiar Windows UI typography keeps the household panel approachable. Use weight and size for hierarchy, not decorative type effects.

### Hierarchy
- **Display** (700, `clamp(25px, 4vw, 38px)`, 1.12 line-height): Section headings.
- **Title** (650–750, 14–34px): Panel brand, card headings, and prominent controls.
- **Body** (400, 14px, 1.5 line-height): Explanatory and utility content.
- **Label** (600, approximately 0.92em): Tabs, quick links, and compact controls.

## Layout

The desktop panel is centered in a maximum 960px column, with search, quick links, and primary navigation stacked above one flexible content area. Keep 12px between major groups and 16px internal card padding. The search control may grow to 760px while remaining centered.

At widths up to 760px, the panel uses 10px side insets, the search selector gets its own row, quick links wrap, and navigation becomes a four-column grid. Utility content remains within the viewport; do not rely on horizontal scrolling to expose primary navigation labels.

## Elevation & Depth

Use a hybrid of subtle borders, structural shadows, and optional user-enabled glow. Cards use `0 16px 38px rgba(0,0,0,.22)`; the search surface uses `0 12px 36px rgba(0,0,0,.3)`. Blur and glow are theme controls, not global assumptions.

## Shapes

The default theme uses 10px control corners, a 14px navigation container, and 18px content cards; users may change these values through the editor. Search and quick-link controls are pill-shaped by default. Selected states use the current accent color.

## Components

### Buttons
- **Shape:** 10px for utility buttons; pill-shaped for the primary search action.
- **Primary:** Crimson fill with white text; 42px high in the search bar.
- **Hover / Focus:** Crimson hover treatment; keyboard focus uses a 2px light-crimson outline with 2px offset.
- **Disabled:** Reduce opacity and use a not-allowed cursor.

### Chips
- **Style:** Compact rounded controls with a quiet border and muted text.
- **State:** Selected chips use the crimson accent; unselected chips remain transparent and outlined.

### Cards / Containers
- **Corner Style:** 18px.
- **Background:** Smoked Surface with a thin rose-tinted border.
- **Shadow Strategy:** Use the card shadow for separation from the page background.
- **Internal Padding:** 16px.

### Inputs / Fields
- **Style:** Dark fill, thin pale-rose border, and 10px corners; the combined search bar is pill-shaped.
- **Focus:** 2px light-crimson outline with 2px offset.
- **Error / Disabled:** Preserve explicit status colors and use reduced opacity for disabled controls.

### Navigation
- **Style:** Compact horizontal tabs on desktop; four-column grid on mobile.
- **State:** Unselected labels are muted; selected tab gets a subtle crimson surface and inset underline.
- **Quick links:** Centered pill controls that wrap on mobile instead of being clipped.

### Status Charts
Lead with one wide multi-series TCP latency chart and a short legend whose service toggles also control collection. Place one compact graph per selected service below it; use the current theme for axes, state colors for outcomes, and official site favicons with a short-label fallback. Label the data as local observations, never as public outage reports or gameplay latency.

### Theme Editor
Changes preview immediately and are saved explicitly. The editor exposes presets, colors, background, opacity, blur, glow, spacing, scale, typography, and custom CSS; custom CSS is limited to 12 KB and cannot import or load external resources.

### Music Player
Use a single centered player surface with the detected site and track metadata above the seek bar. Keep play/pause visually primary; previous/next controls are disabled when the active site does not expose them. Source selection appears only when more than one supported music tab is detected.

### Dota Guide Panel
Use the currently selected theme, with a left-aligned guide description and one prominent external action. The forest artwork is only the default Dota panel background. Keep the scope clear: the panel opens the user-provided BattlePass guide and does not reproduce or claim to update its contents.

## Do's and Don'ts

### Do:
- **Do** keep search and saved websites ahead of secondary utilities.
- **Do** let the user choose a preset, color palette, background image, blur/glow, or custom CSS.
- **Do** use `static/forest.svg` only for the forest preset.
- **Do** report when the optional music extension is not connected or a site cannot perform a requested control.
- **Do** preserve the Russian interface and the household-PC context.
- **Do** keep selected states and keyboard focus visible.

### Don't:
- **Don't** force the forest palette when another theme is selected.
- **Don't** let any background or custom theme obscure labels, controls, or status text.
- **Don't** embed or imply live Dota statistics in the external-guide shortcut.
