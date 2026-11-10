"""Wer war an einem Stichtag Mitglied im S&P 500? – abgeleitet aus dem Änderungsprotokoll (index_changes).

Regel je Ticker:
- Gibt es Ereignisse am oder vor dem Stichtag, entscheidet das letzte davon: aufgenommen -> Mitglied,
  entfernt -> kein Mitglied.
- Gibt es nur spätere Ereignisse, entscheidet das erste davon: Wird der Ticker später entfernt, war er
  am Stichtag schon drin (Aufnahme liegt vor Beginn des Protokolls); wird er später aufgenommen, noch nicht.
- Ticker ohne jedes Ereignis gelten nicht als Mitglied.

Bekannte Grenze: Umbenennungen (z. B. FB -> META) führt das Protokoll unter verschiedenen Tickern.
"""

from datetime import datetime


def members_at(changes: list[dict], day: datetime) -> set[str]:
    """changes: Dokumente aus index_changes mit date, added, removed."""
    events: dict[str, list[tuple[datetime, str]]] = {}
    for change in changes:
        if change.get("added"):
            events.setdefault(change["added"], []).append((change["date"], "added"))
        if change.get("removed"):
            events.setdefault(change["removed"], []).append((change["date"], "removed"))

    members = set()
    for ticker, ticker_events in events.items():
        ticker_events.sort()
        before = [kind for date, kind in ticker_events if date <= day]
        if before:
            is_member = before[-1] == "added"
        else:
            is_member = ticker_events[0][1] == "removed"
        if is_member:
            members.add(ticker)
    return members