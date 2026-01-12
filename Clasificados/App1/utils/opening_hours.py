{
  "is_open": True|False,
  "label": "Abierto"|"Cerrado",
  "detail": "Cierra a las 18:00"|"Abre mañana 09:00"|"...",
  "closes_at_iso": "2025-09-04T18:00:00-03:00" | None,
  "next_open_iso": "2025-09-05T09:00:00-03:00" | None,
  "today_ranges": [["09:00","13:00"],["16:00","20:00"]],
  "week_ranges": {...},
  "schema": [ { dayOfWeek, opens, closes }, ... ]
}
