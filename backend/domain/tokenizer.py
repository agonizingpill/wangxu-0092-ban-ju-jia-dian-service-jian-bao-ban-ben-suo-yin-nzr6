import re
import unicodedata

TOKENS = re.compile(r"[a-z0-9]+|[\u3400-\u9fff]+")
HAN = re.compile(r"[\u3400-\u9fff]")


def tokenize(text):
    normalized = unicodedata.normalize("NFKC", text).casefold()
    terms = []
    for match in TOKENS.finditer(normalized):
        word = match.group()
        if HAN.match(word):
            terms.extend(word)
            terms.extend(left + right for left, right in zip(word, word[1:]))
        else:
            terms.append(word)
    return terms
