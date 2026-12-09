"""Local-only follow-up query expansion; search itself is routed to Core."""
import re

def requested(q):
    return bool(re.search(r'найди|найти|поищи|погугли|в интернете',q,re.I))

def followup(q, rows):
    if not re.fullmatch(r'\s*(?:а\s+)?(?:какая стоимость|сколько стоит|сколько это стоит|какая цена|а дешевле|найди дешевле|другие даты)[?! .]*',q,re.I):
        return None
    for role,text in reversed(rows):
        if role=='user' and (requested(text) or re.search(r'билет|рейс|видеокарт|купить',text,re.I)):
            return text+'; '+q
    return None

