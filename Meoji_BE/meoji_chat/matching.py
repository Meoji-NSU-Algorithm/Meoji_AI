"""Conservative Korean keyword matching without substring collisions."""
import re

ALIASES = {'아이': ('아이', '어린이', '아동', '유아'), '가족': ('가족', '패밀리'),
           '데이트': ('데이트', '연인', '커플')}
PARTICLES = ('', '은', '는', '이', '가', '을', '를', '과', '와', '랑', '이랑', '도', '만',
             '에게', '에', '에서', '으로', '로', '의', '들', '들이', '들을', '들과', '들끼리', '와의')


def tokens(text):
    return re.findall(r'[가-힣A-Za-z0-9]+', text.casefold())


def contains_term(text, term):
    variants = ALIASES.get(term, (term,))
    words = set(tokens(text))
    return any(variant.casefold() + suffix in words for variant in variants for suffix in PARTICLES)


def preference_match(event, term):
    variants = {v.casefold() for v in ALIASES.get(term, (term,))}
    if any(tag.strip().casefold() in variants for tag in event['tags']):
        return True
    return contains_term(event['title'] + ' ' + event['description'], term)


def is_more(message):
    return bool(re.fullmatch(r'\s*(?:(?:다른|다음)\s*(?:행사|추천)(?:도)?(?:\s*(?:추천|보여줘|보여주세요|해줘))?|더\s*(?:보기|보여줘|보여주세요))\s*[.!?]?\s*', message))


def detail_index(message):
    ordinal = re.search(r'(?<!\d)([1-3])\s*(?:번|번째)', message)
    index = 0 if re.search(r'첫\s*번째', message) else int(ordinal[1])-1 if ordinal else None
    return index if index is not None and re.search('자세|상세|어디|장소|얼마|가격|언제|시간', message) else None
