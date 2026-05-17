# bovApp Web UI kit

The web companion to the Android app. Same data, more density. Used for:
- Editing the per-bus calendar like a spreadsheet
- Asking the AI longer questions (full chat)
- Generating and downloading documents (Excel, PDF budgets)
- Full-resolution dashboards

## Files

- `index.html` — composed prototype with sidebar nav. Click between Dashboard, Calendar, Chat, Documents.
- `components.jsx` — shared web primitives: `Sidebar`, `TopBar`, `WebCard`, `WebButton`, `WebAmount`.
- `DashboardView.jsx` — three-bus overview with chart placeholders.
- `CalendarView.jsx` — Excel-style monthly grid with inline editing.
- `ChatView.jsx` — full-height AI chat with tool-call cards.
- `DocumentsView.jsx` — generated documents list.
