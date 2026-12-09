"""Local commands, shared by typed and transcribed input."""
import re

RULES = (
    (r"(?:покажи животик|перевернись(?: на спину)?|ляг на спину|ложись на спину|лежи на спине)", "back", "Переворачиваюсь."),
    (r"(?:ложись|ляг|лежать|лежи|полежи|отдыхай|лечь)", "lie", "Укладываюсь."),
    (r"(?:улыбнись|улыбаться|порадуйся)", "happy", "Улыбаюсь."),
    (r"(?:спать|спи|поспи|засыпай|ложись спать|спать ложись|иди спать|ляг спать)", "sleep", "Устраиваюсь спать."),
    (r"(?:встань|садись|сядь|сидеть|просыпайся|проснись)", "sit", "Сажусь."),
    (r"(?:потянись|потянуться)", "stretch", "Потягиваюсь."),
    (r"(?:зевни|позевай|зевать)", "yawn", "Зеваю."),
    (r"(?:погрусти|грусти)", "sad", "Грущу."),
    (r"удивись", "surprised", "Удивляюсь."),
)

def normalize(text):
    return ' '.join(re.sub(r'[^а-яёa-z0-9 ]', ' ', text.casefold()).split())

def command(text):
    text = normalize(text)
    text = re.sub(r'\b(?:кить|китя|китю|кит|пожалуйста|давай|ну|пока|обратно|уже|немного)\b', '', text)
    text = ' '.join(text.split())
    for pattern, state, reply in RULES:
        if re.fullmatch(pattern, text):
            return state, reply
    return None
