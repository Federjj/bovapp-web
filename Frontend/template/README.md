# bovApp — Design System

> Voice-first operations app for small bus fleet owners. Track which buses ran, log expenses by voice, view earnings calendars, ask an AI assistant about money.

bovApp is a mobile-first (Android primary, web secondary) tool for managing a small fleet of route buses. The primary user is a fleet owner — likely older, hands often busy — who wants to pull out the phone, say _"k1r no trabajó hoy"_ or _"400 soles en llantas"_, and have it logged. Everything else (calendars, dashboards, AI reports) wraps around that one core action.

## Product surfaces

| Surface | Status | Notes |
|---|---|---|
| **Android app** | Primary | Voice-first home screen, mic always at thumb. Calendar per bus, expense entry, AI chat, dashboards (simplified). |
| **Web app** | Secondary | Same data, more density. Editable Excel-style calendar, document generation, full dashboards. |

## Sources & inputs

There was no existing codebase, Figma file, brand assets, font files or logo. The design system below is **inferred from the product specification**, a detailed Spanish-language PRD covering:

- Voice-driven expense + day-status logging (Whisper → DeepSeek → TTS pipeline)
- A calendar view per bus, colored green (worked) / red (didn't work) / grey (no record)
- AI-generated budgets, projections and reports stored as documents
- FastAPI / PostgreSQL / Redis / Docker backend

**Substitutions**:

- **Logo** — drawn here as a temporary wordmark + glyph. Replace with the real one.
- **Fonts** — using `Manrope` (UI/body) and `JetBrains Mono` (numbers) from Google Fonts. No brand font specified.
- **Icons** — using `Lucide` via CDN. No icon set specified.
- **Brand colors** — azul petróleo (`#14525E`) primary, cool neutrals, iOS-style glass surfaces.

## Brand voice & audience

- The user is **Ramiro** — the admin/owner, Peruvian Spanish speaker, practical, not a tech enthusiast.
- The app must feel **like a trusted tool**, not a flashy tech product. Calm, warm, large hit targets, plain words.
- Every flow should answer: "could Ramiro do this in 3 seconds while standing at a bus stop?"

## Content fundamentals

**Language:** Spanish (Peruvian register). Currency: Peruvian soles (S/).

**Tone:** Plain, direct, warm. Like a competent helper, not a "smart assistant".

**Voice:** Second-person informal (`tú`), short imperatives. Never corporate. Never cute. Never emoji.

| ✅ Do | ❌ Don't |
|---|---|
| "Listo, registré S/ 400 en llantas." | "¡Genial! 🎉 He añadido tu gasto a la base de datos." |
| "¿De qué bus fue la ruta extra?" | "Para poder procesar tu solicitud, necesitaría saber a qué unidad te refieres." |
| "k1r no trabajó hoy." | "El vehículo k1r ha sido marcado como inactivo para la fecha actual." |
| "Hoy ganaste S/ 480." | "Tus ingresos del día de hoy ascienden a la cantidad de S/ 480." |

**Casing:** Sentence case everywhere. Bus aliases stay lowercase exactly as the user types/says them (`k1r`, `p2r`, `m3p`). Amounts always with the `S/` prefix and a non-breaking space: `S/ 400`.

**Numbers:** Always tabular (`tnum`), thousand separator is comma in display (`S/ 1,200`). In voice TTS output, the cleaner model rewrites them as words ("mil doscientos soles").

**Status words:** "Trabajó" / "No trabajó" / "Sin registro" — never "activo/inactivo", "on/off".

**Error copy:** Apologize once, in one sentence, then offer the next action. _"No te entendí bien. ¿Puedes repetirlo?"_ — never "An error has occurred."

**Emoji:** Never. Use Lucide icons or color dots instead.

## Visual foundations

**Color vibe.** Cool, confident, slightly desaturated — like dawn over a depot. Petroleum blue brand, cool off-white surfaces, with iOS-style translucency for floating UI. A confident **azul petróleo** primary (`#14525E`) — deep, calm, owns the screen without shouting — grounded by cool off-white (`#F4F7F8`) and a near-black ink (`#0F1A1D`). Status reds and greens are muted (no neon), so a calendar full of them still reads calmly. **iOS-style glassmorphism** appears in floating chrome (tab bar, top prompts, voice screen pills): translucent surfaces with `backdrop-filter: blur(24px) saturate(180%)` for a sense of depth without skeuomorphism.

**Backgrounds.** Solid colors for most surfaces — no gradients, no patterns, no illustration washes. The app surface is `--bg` cool off-white; cards sit slightly lighter `--surface`; floating UI (tab bar, prompt button) uses glass (`var(--glass-bg)` + `backdrop-filter`). The voice screen flips to `--ink` dark when listening (high-contrast moment of focus).

**Type.**
- `Manrope` for everything UI. Weights 400 / 500 / 600 / 700 / 800.
- `JetBrains Mono` for currency amounts and dates in tables, so digits line up.
- A large display scale (38–56px) is reserved for **amounts** — the headline of a screen is rarely a word, usually a number.

**Scale (mobile).** Base 16px. Steps: 12 / 14 / 16 / 18 / 22 / 28 / 38 / 56. Line-heights are generous (1.4 for body, 1.1 for display) — older eyes, sometimes outdoors.

**Spacing.** 4px base unit. Steps: 4 / 8 / 12 / 16 / 24 / 32 / 48 / 64. Cards have 16px internal padding on mobile, 24px on web. Touch targets minimum **48×48**, voice button **96×96**.

**Corner radii.** Rounded but not toy-like. `4` (chips), `12` (cards, buttons), `20` (large surface), `999` (pill / voice button).

**Shadows.** Two-stop, cool-tinted. Soft on the ink.
- `--shadow-1`: `0 1px 2px rgb(26 24 21 / 0.06), 0 1px 1px rgb(26 24 21 / 0.04)` — resting cards
- `--shadow-2`: `0 8px 24px rgb(26 24 21 / 0.10), 0 2px 6px rgb(26 24 21 / 0.06)` — active mic / floating sheets
- No inner shadows.

**Borders.** `1px solid var(--line)` (`#EBE6DC`). Used sparingly — color and elevation do most of the work. Inputs use border (not fill) to stay calm.

**Hover / press states.**
- Hover: 4% darker fill, no scale change.
- Press: 8% darker fill **and** a 0.98 scale on big primary buttons. Voice button has a custom pulse.
- Disabled: 40% opacity, no border change.

**Transparency & blur.** Reserved for: (1) the modal scrim (ink at 50%, no blur — clearer for older eyes), (2) the bottom safe-area gradient under the voice button so it floats over scrolling content.

**Imagery.** No stock photos. No illustrations. If a screen needs warmth, use generous whitespace + a single large number. The "hero" of a screen is data.

**Animation.**
- Standard easing: `cubic-bezier(0.2, 0.8, 0.2, 1)` — assertive ease-out.
- Durations: 150ms (small UI), 240ms (sheet enter), 400ms (page transition).
- Never bouncy. Never spring overshoot. Calm.
- One exception: the voice mic button **pulses** while listening (1.2s scale loop) and shows a live waveform.

**Layout rules.**
- Mobile content max-width = full bleed, 16px gutters.
- Web content max-width = 1200px, centered.
- The voice mic is **always reachable** at the bottom of every mobile screen — fixed, never scrolls away.
- Tab bar at bottom on mobile (Android conventions for the thumb zone).

## Iconography

**System:** [Lucide](https://lucide.dev) loaded from CDN (`https://cdn.jsdelivr.net/npm/lucide@latest`). Stroke-based icons at **2px stroke**, **24px** default size on mobile, **20px** on web.

**Why Lucide:** open-source, friendly geometric style that pairs well with Manrope, and it has every domain icon we need (bus, calendar, mic, file-spreadsheet, trending-up, receipt).

**Used icons (core set):**
`mic`, `mic-off`, `bus`, `calendar`, `calendar-days`, `receipt`, `wallet`, `trending-up`, `trending-down`, `file-spreadsheet`, `file-text`, `download`, `plus`, `pencil`, `check`, `x`, `chevron-left`, `chevron-right`, `more-vertical`, `home`, `bar-chart-3`, `message-circle`, `sparkles` (only on the AI chat affordance), `arrow-up-right`, `circle`, `circle-check`, `circle-x`.

**Status dots.** Calendar cells and bus rows use solid 8px color dots, not icons:
- Worked → `--worked` green
- Didn't work → `--not-worked` red
- No record → `--no-record` warm grey

**Emoji:** Never. Even where it would be tempting (success toasts), use a Lucide `check` icon in a colored circle.

**Unicode:** Only for the currency prefix `S/` (typed, not stylized) and the non-breaking space between it and the number.

---

## Index

```
README.md                  ← you are here
colors_and_type.css        ← tokens (CSS custom properties)
fonts/                     ← (Google Fonts loaded via CDN)
assets/
  logo.svg                 ← wordmark + glyph
  logo-mark.svg            ← glyph only
preview/                   ← token preview cards
  01-logo.html
  02-colors-primary.html
  ...
ui_kits/
  android/                 ← Primary mobile UI kit
    index.html             ← click-through prototype
    README.md
    *.jsx                  ← components
  web/                     ← Secondary web UI kit
    index.html
    README.md
    *.jsx
```

## Key reference rules (cheat sheet)

1. **Voice button is always one thumb away.** It is the brand.
2. **Numbers are the heroes.** Big, tabular, in Mono.
3. **Green / red are reserved for worked / didn't-work.** Don't use them for buttons.
4. **Azul petróleo `#14525E` is the only call-to-action color.** One per screen.
5. **No gradients, no emoji, no stock imagery.**
6. **Sentence case, `tú`, short Spanish sentences.**
7. **Touch targets ≥ 48px, voice button = 96px.**
