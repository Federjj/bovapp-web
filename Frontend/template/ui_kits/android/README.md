# bovApp Android UI kit

Click-through prototype of the Android app. **Voice-first**: the mic CTA lives in the bottom tab bar at all times, elevated above the row so it's clearly the most important action on every screen.

## Files

- `index.html` — composed prototype. Two modes: side-by-side overview of all screens, and a single interactive phone you can click through.
- `PhoneFrame.jsx` — Android-style bezel (412×892), status bar + gesture bar. Themable via `dark` + `bg` props.
- `components.jsx` — shared primitives: `Icon` (Lucide), `Button`, `BusChip`, `StatusPill`, `TabBar`, `ScreenHeader`, `Card`, `Amount`.
- `HomeScreen.jsx` — voice prompt, today's per-bus status, recent activity.
- `VoiceScreen.jsx` — full-bleed dark voice capture; three phases (listening / parsed / saved) animate automatically.
- `CalendarScreen.jsx` — bus selector, summary card, calendar grid (verde/rojo/gris), expense list.
- `DashboardScreen.jsx` — three-bus rollup with comparison bars, AI insight, document list.

## Conventions used here

- All amounts use the `Amount` component (mono, tabular, `S/` prefix).
- All icons go through the `Icon` component which renders Lucide via the global `lucide.createIcons`.
- Tab bar is `position: absolute` over the screen content so screens scroll under it with a soft fade.
