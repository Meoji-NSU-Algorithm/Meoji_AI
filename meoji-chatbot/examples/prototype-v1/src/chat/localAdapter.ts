import { events } from './events';
import { emptyContext, type ChatAdapter, type ChatRequest, type ChatResponse, type Context } from './types';
export const DEMO_TODAY = '2026-11-12';
function addDays(date: string, count: number) { const d = new Date(date + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate()+count); return d.toISOString().slice(0,10); }
export function respond({ message, context }: ChatRequest, today = DEMO_TODAY): ChatResponse {
 const text = message.trim();
 if (!text) throw new Error('질문을 입력해 주세요.');
 const c: Context = /초기화|처음부터/.test(text) ? emptyContext() : {...context, preferences:[...context.preferences]};
 let understood = /초기화|처음부터|추천|행사|보여|다른/.test(text);
 for (const area of ['천안','아산','서울']) if(text.includes(area)) {c.area=area; understood=true;}
 for (const category of ['음악','전시','체험','축제'] as const) if(text.includes(category)) {c.category=category; understood=true;}
 if(/공연|콘서트|재즈/.test(text)) {c.category='음악'; understood=true;}
 if(/전체 지역|지역 무관/.test(text)) {delete c.area; understood=true;}
 if(/전체 장르|장르 무관/.test(text)) {delete c.category; understood=true;}
 if(/무료/.test(text)) {c.maxPrice=0; understood=true;}
 const price=text.match(/(\d[\d,]*)\s*(만)?\s*원/);
 if(price) {c.maxPrice=Number(price[1].replaceAll(',',''))*(price[2]?10000:1); understood=true;}
 if(/유료도|가격 무관|예산 해제/.test(text)) {delete c.maxPrice; understood=true;}
 if(/실내/.test(text)) {c.indoor=true; understood=true;}
 if(/야외|실외/.test(text)) {c.indoor=false; understood=true;}
 if(/장소 무관/.test(text)) {delete c.indoor; understood=true;}
 if(/주말/.test(text)) {const day=new Date(today+'T00:00:00Z').getUTCDay(); const offset=day===0?-1:6-day; c.from=addDays(today,offset+(/다음 주말/.test(text)?7:0)); c.to=addDays(c.from,1); understood=true;}
 if(/오늘/.test(text)) {c.from=today;c.to=today;understood=true;}
 if(/날짜 무관/.test(text)) {delete c.from;delete c.to;understood=true;}
 if(/취향 초기화/.test(text)) c.preferences=[];
 for(const tag of ['가족','아이','데이트','혼자','친구','잔잔한','활기찬']) if(text.includes(tag)) {c.preferences=Array.from(new Set([...c.preferences,tag])); understood=true;}
 if(!understood) return {message:'아직 그 표현은 이해하지 못했어요. 지역(천안·아산·서울), 장르, 무료/예산, 실내/야외, 이번 주말과 취향을 알려 주세요.',context:c,recommendations:[]};
 const ranked=events.filter(e=>(!c.area||e.area===c.area)&&(!c.category||e.category===c.category)&&(c.maxPrice===undefined||e.price<=c.maxPrice)&&(c.indoor===undefined||e.indoor===c.indoor)&&(!c.from||e.date>=c.from)&&(!c.to||e.date<=c.to))
 .map(event=>({event,score:event.tags.filter(t=>c.preferences.includes(t)).length}))
 .sort((a,b)=>b.score-a.score||a.event.date.localeCompare(b.event.date)||a.event.id.localeCompare(b.event.id)).slice(0,3)
 .map(({event,score})=>({event,reasons:score?event.tags.filter(t=>c.preferences.includes(t)).map(t=>`${t} 취향과 일치`):['선택한 조건에 맞는 행사']}));
 return {message:ranked.length?`조건에 맞는 샘플 행사 ${ranked.length}개를 골랐어요. 취향 일치 수, 날짜 순으로 추천해요.`:'조건에 맞는 샘플 행사가 없어요. “가격 무관”, “전체 장르”, “날짜 무관”으로 조건을 넓혀 보세요.',context:c,recommendations:ranked};
}
export const localAdapter: ChatAdapter = { reply: async request => respond(request) };
