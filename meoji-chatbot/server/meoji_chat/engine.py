"""Grounded retrieval: hard constraints first, explainable preference ranking second."""
import re
from .matching import contains_term, preference_match, is_more, detail_index
from datetime import date, datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
TASTES = ['가족', '아이', '데이트', '혼자', '친구', '재즈', '클래식', '사진', '미술', '야경', '자연', '전통', '음식']
REGIONS = ['천안', '아산', '서울', '부산', '대구', '인천', '광주', '대전', '울산', '세종', '경기', '강원', '충북', '충남', '전북', '전남', '경북', '경남', '제주', '수원', '청주', '전주', '공주']
CATEGORY_WORDS = {'음악':'공연', '콘서트':'공연', '연극':'공연', '뮤지컬':'공연', '공연':'공연', '전시':'전시', '체험':'체험', '축제':'축제', '계절행사':'계절행사'}


def today_kst():
    return datetime.now(KST).date()


_REQUEST = re.compile(r'추천|찾아|알려|보여|있어|있나|뭐\s?있|볼\s?만한|갈\s?만한')
_SCOPE_WORDS = '|'.join(map(re.escape, [*REGIONS, *CATEGORY_WORDS]))
# Follow-up phrasing that refines the current search instead of starting a new one.
_FOLLOW_UP = re.compile(rf'에서도|(?:{_SCOPE_WORDS})(?:은|는)?도|바꿔|변경|그대로|같은 조건|대신|말고|제외|빼고|무관|해제|다른|더 보기')
# Province names end in 도 ("경기도 축제") and must not read as "경기도(also)".
_PROVINCE = re.compile(r'(경기|강원|제주|충청남|충청북|전라남|전라북|경상남|경상북)도')


def is_new_request(message):
    """A full request naming its own region or category starts a fresh search, so hard
    filters from the previous turn (price, dates, indoor, region, category) do not carry over.
    Short follow-ups such as "부산도", "무료만", "전시는?" or "다른 행사" keep them."""
    text = _PROVINCE.sub(lambda m: m[1], message)
    names_scope = any(word in text for word in [*REGIONS, *CATEGORY_WORDS])
    return names_scope and bool(_REQUEST.search(text)) and not _FOLLOW_UP.search(text)


def parse(message, previous, today):
    if is_new_request(message):
        # Keep only the user's standing tastes and bookmark opt-in.
        previous = {k: v for k, v in previous.items() if k in ('preferences', 'use_bookmarks')}
    c = dict(previous)
    c['preferences'] = list(previous.get('preferences', []))
    recognized = bool(re.search('추천|행사|보여|찾아|다른|더 보기', message))
    if re.search('처음부터|전체 초기화|^초기화$', message):
        return {'preferences': []}, True, None
    if '취향 초기화' in message:
        c['preferences'] = []
        recognized = True
    # Explicit exclusions take precedence over positive keyword matching.
    region_pattern = '|'.join(map(re.escape, REGIONS))
    separator = r'(?:과|와|이랑|랑|및|,|·|/)'
    exclusion = rf'(?:{region_pattern})(?:\s*{separator}\s*(?:{region_pattern}))*(?:은|는|을|를)?\s*(?:말고|제외|빼고)'
    included_text = re.sub(exclusion, ' ', message)
    locations = sorted((message.find(region), region) for region in REGIONS if region in message)
    if locations:
        positive = [region for _, region in locations if region in included_text]
        if not positive:
            return c, True, '제외할 지역 대신 찾아볼 지역을 알려 주세요.'
        c['areas'] = list(dict.fromkeys(positive))
        c.pop('area', None)
        recognized = True
    for word, category in CATEGORY_WORDS.items():
        if word in message:
            if re.search(re.escape(word) + r'(?:은|는|을|를)?\s*(말고|제외|빼고)', message):
                c['exclude_category'] = category
                c.pop('category', None)
            else:
                c['category'] = category
                if c.get('exclude_category') == category:
                    c.pop('exclude_category', None)
            recognized = True
    if '무료' in message:
        c['free_only'] = True
        c['max_price'] = 0
        recognized = True
    price = re.search(r'(\d[\d,]*(?:\.\d+)?)\s*(만|천)?\s*원', message)
    if price:
        amount = float(price[1].replace(',', '')) * {'만':10000, '천':1000, None:1}[price[2]]
        if not 0 <= amount <= 10000000:
            return c, True, '예산은 0원부터 1,000만원 사이로 알려 주세요.'
        c['max_price'] = int(amount)
        c['free_only'] = amount == 0
        recognized = True
    if '실내' in message or '야외' in message or '실외' in message:
        c['indoor'] = '실내' in message
        recognized = True
        if re.search(r'실내(?:은|는|을|를)?\s*(말고|제외|빼고)', message):
            c['indoor'] = False
        if re.search(r'(야외|실외)(?:은|는|을|를)?\s*(말고|제외|빼고)', message):
            c['indoor'] = True
    for words, fields in [(['전체 지역','지역 무관'],['area','areas']), (['전체 장르','장르 무관'],['category','exclude_category']),
                          (['가격 무관','유료도','무료 말고','예산 해제'],['max_price','free_only']),
                          (['장소 무관'],['indoor']), (['날짜 무관'],['from','to'])]:
        if any(word in message for word in words):
            for field in fields:
                c.pop(field, None)
            recognized = True
    dates = re.findall(r'\d{4}-\d{2}-\d{2}', message)
    if dates:
        try:
            begin, end = date.fromisoformat(dates[0]), date.fromisoformat(dates[-1])
            if begin > end:
                raise ValueError()
            c['from'], c['to'] = str(begin), str(end)
        except ValueError:
            return c, True, '날짜를 YYYY-MM-DD 형식으로, 시작일이 종료일보다 늦지 않게 입력해 주세요.'
        recognized = True
    elif '주말' in message:
        # On Sunday the current weekend starts yesterday.
        offset = 5-today.weekday()
        if '다음' in message:
            offset += 7
        begin = today + timedelta(days=offset)
        c['from'], c['to'] = str(begin), str(begin+timedelta(days=1))
        recognized = True
    elif '내일' in message or '오늘' in message:
        day = today + timedelta(days=1 if '내일' in message else 0)
        c['from'] = c['to'] = str(day)
        recognized = True
    elif re.search(r'\d+월|\d+일|다음 주|이번 주', message):
        return c, True, '날짜는 “이번 주말”, “내일” 또는 “2026-11-21”처럼 알려 주세요.'
    for taste in TASTES:
        if contains_term(message, taste):
            if re.search(re.escape(taste)+r'\s*(말고|제외|빼고|싫)', message):
                c['preferences'] = [t for t in c['preferences'] if t != taste]
            elif taste not in c['preferences']:
                c['preferences'].append(taste)
            recognized = True
    if '찜 기반' in message:
        c['use_bookmarks'] = True
        recognized = True
    if '찜 사용 안' in message:
        c['use_bookmarks'] = False
        recognized = True
    return c, recognized, None


def matches(e, c, today):
    if e['end_date'] < str(today):
        return False
    region_text = e['area'] + ' ' + e['address'] + ' ' + e['venue']
    # Alias provincial short names to full administrative names.
    aliases = {'충남':'충청남도','충북':'충청북도','전남':'전라남도','전북':'전북특별자치도','경남':'경상남도','경북':'경상북도'}
    areas = c.get('areas') or ([c['area']] if c.get('area') else [])
    if areas and not any(area in region_text or aliases.get(area, area) in region_text for area in areas):
        return False
    if c.get('category') and c['category'] != e['category']:
        return False
    if c.get('exclude_category') == e['category']:
        return False
    if c.get('free_only') and e['is_free'] is not True:
        return False
    if 'max_price' in c:
        price = 0 if e['is_free'] is True else e['price']
        if price is None or price > c['max_price']:
            return False
    if 'indoor' in c and e['indoor'] is not c['indoor']:
        return False
    # Date overlap, not start-date containment: multi-day events stay eligible.
    return not ((c.get('from') and e['end_date'] < c['from']) or (c.get('to') and e['start_date'] > c['to']))


def respond(message, state, events, today=None, bookmark_tags=(), intent=None):
    today = today or today_kst()
    previous = state.get('context', {})
    context, understood, issue = parse(message, previous, today)
    if intent and not re.search('초기화|전체 지역|전체 장르|무관|해제|말고|제외|빼고|유료도|상세|자세|다른|더 보기', message):
        # Guardrail: the local model may only add soft taste preferences from a fixed list.
        # Region, date, budget, indoor and category come from the user's explicit words only,
        # so a fluent but wrong model output cannot change the search scope.
        model_tastes = [t for t in intent.get('preferences', []) if t in TASTES]
        if model_tastes:
            context['preferences'] = list(dict.fromkeys([*context.get('preferences', []), *model_tastes]))[:20]
            understood = True
    result = dict(message='', context=context, recommendations=[], source='Meoji 행사 DB',
                  as_of=datetime.now(KST).isoformat(timespec='seconds'), total=0, engine='grounded-rules')
    next_state = dict(state, context=context)
    if issue:
        result['message'] = issue
        result['context'] = previous
        return result, state
    ordinal_index = detail_index(message)
    detail = ordinal_index is not None
    if detail:
        last_ids = state.get('last_ids', [])
        e = next((e for e in events if ordinal_index < len(last_ids) and e['id'] == last_ids[ordinal_index]), None)
        if not e:
            result['message'] = '이전 추천을 찾을 수 없거나 행사가 종료됐어요. 다시 추천을 요청해 주세요.'
        else:
            result['message'] = f"{e['title']}의 등록 정보를 확인했어요. 요금·운영 시간은 행사 공식 안내에서도 확인해 주세요."
            result['recommendations'] = [dict(event=e, reasons=['이전 추천 행사 상세'])]
            result['total'] = 1
        return result, state
    if not understood:
        result['message'] = '원하는 지역·장르·예산·날짜를 알려 주세요. 예: “천안 이번 주말 무료 축제”, “1번 자세히”.'
        return result, state
    if not events:
        result['message'] = '조회 가능한 진행 중·예정 행사가 없습니다. 행사 DB와 수집 상태를 확인해 주세요.'
        next_state['last_ids'] = []
        return result, next_state
    ranked = rank_events(events, context, today, bookmark_tags)
    if is_more(message):
        excluded = set(state.get('shown_ids', []))
        ranked = [row for row in ranked if row[1]['id'] not in excluded]
    result['total'] = len(ranked)
    result['recommendations'] = [dict(event=e,reasons=reasons) for _,e,reasons in ranked[:3]]
    ids = [r['event']['id'] for r in result['recommendations']]
    next_state['last_ids'] = ids
    next_state['shown_ids'] = (state.get('shown_ids', []) + ids)[-100:] if is_more(message) else ids
    if ids:
        result['message'] = f"조건에 맞는 행사 {len(ranked)}개 중 먼저 살펴볼 {len(ids)}개를 골랐어요."
    elif is_more(message):
        result['message'] = '이 조건에서는 더 보여드릴 행사가 없어요. 지역이나 날짜를 바꿔 볼까요?'
    else:
        result['message'] = explain_empty(events, context, today)
    return result, next_state


def explain_empty(events, context, today):
    areas = context.get('areas') or ([context['area']] if context.get('area') else [])
    region = '·'.join(areas)
    if areas and not any(matches(event, {'areas': areas}, today) for event in events):
        wider = {key: value for key, value in context.items() if key not in ('area', 'areas')}
        count = sum(matches(event, wider, today) for event in events)
        next_step = f'“전체 지역”으로 넓히면 다른 조건에 맞는 행사가 {count}개 있어요.' if count else (
            '“전체 지역”이나 “날짜 무관”으로 조건을 넓혀 볼까요?'
        )
        return f'현재 등록된 진행 중·예정 행사 중 {region} 행사는 없어요. {next_step}'
    for keys, command in ((('max_price', 'free_only'), '가격 무관'),
                          (('from', 'to'), '날짜 무관'),
                          (('areas', 'area'), '전체 지역'),
                          (('category', 'exclude_category'), '전체 장르'),
                          (('indoor',), '장소 무관')):
        if not any(key in context for key in keys):
            continue
        adjusted = {key: value for key, value in context.items() if key not in keys}
        count = sum(matches(event, adjusted, today) for event in events)
        if count and command == '장소 무관':
            return f'실내·야외를 확인할 수 없는 행사는 임의로 분류하지 않아요. “장소 무관”으로 바꾸면 {count}개를 찾을 수 있어요.'
        if count:
            return f'지금 조건에 모두 맞는 행사는 없어요. “{command}”이라고 하면 {count}개를 찾을 수 있어요.'
    return '지금 조건에 모두 맞는 행사는 없어요. “초기화” 후 지역이나 날짜를 다시 골라 볼까요?'


def rank_events(events, context, today, bookmark_tags):
    candidates = [e for e in events if matches(e, context, today)]
    tastes = context.get('preferences', [])
    bookmarks = list(bookmark_tags) if context.get('use_bookmarks') else []
    ranked = []
    for e in candidates:
        explicit = [t for t in tastes if preference_match(e, t)]
        inferred = [t for t in bookmarks if preference_match(e, t) and t not in explicit]
        reasons = [f'행사 소개·태그에 “{t}” 포함' for t in explicit]
        reasons += [f'찜한 행사와 “{t}” 태그 일치' for t in inferred[:3]]
        ranked.append((len(explicit)*3+len(inferred), e, reasons or ['선택한 조건을 만족하는 행사']))
    # Ties: time-limited events before long-running fixtures (a show running since 2016 should not
    # lead every list), then the one that ends soonest, so "this weekend" answers feel timely.
    ranked.sort(key=lambda row:(-row[0], is_long_running(row[1]), row[1]['end_date'], row[1]['start_date'], row[1]['id']))
    return ranked


LONG_RUN_DAYS = 90


def is_long_running(event):
    try:
        return (date.fromisoformat(event['end_date']) - date.fromisoformat(event['start_date'])).days > LONG_RUN_DAYS
    except (TypeError, ValueError):
        return False


def needs_llm(message, state, today):
    """Skip deterministic follow-ups and recognized structured constraints."""
    if detail_index(message) is not None or is_more(message):
        return False
    if re.search('초기화|전체 지역|전체 장르|무관|해제|말고|제외|빼고|찜 사용|찜 기반', message):
        return False
    context, _, issue = parse(message, {}, today)
    if issue:
        return False
    # A recognized filter does not mean the rest of the sentence was understood.
    residual = message
    for word in [*REGIONS, *CATEGORY_WORDS, *TASTES]:
        residual = re.sub(re.escape(word) + r'(?:에서|으로|이랑|랑|하고|만|은|는|을|를|에)?', '', residual)
    residual = re.sub(r'\d[\d,.]*\s*(?:만|천)?\s*원|\d{4}-\d{2}-\d{2}|이번 주말|다음 주말|오늘|내일|무료|실내|실외|야외|이하|행사|추천(?:해\s*줘|해\s*주세요)?|찾아\s*줘|보여\s*줘|[\s,.!?~·]+', '', residual)
    if not residual:
        return False
    return not re.fullmatch(r'\s*(행사\s*)?추천(?:해줘|해주세요)?[.!?]?\s*', message)
