import { describe,it,expect } from 'vitest';
import {respond} from './localAdapter';
import {emptyContext} from './types';
const ask=(message:string)=>respond({message,context:emptyContext()});
describe('추천과 대화 맥락',()=>{
 it('조건을 모두 만족하는 Top 3',()=>{const r=ask('천안 이번 주말 무료 실내 추천');expect(r.recommendations.map(x=>x.event.id)).toEqual(['demo-1']);});
 it('후속 조건 유지와 해제',()=>{const a=ask('천안 무료 추천');const b=respond({message:'실내로',context:a.context});expect(b.context).toMatchObject({area:'천안',maxPrice:0,indoor:true});const c=respond({message:'가격 무관',context:b.context});expect(c.context.maxPrice).toBeUndefined();expect(a.context.indoor).toBeUndefined();});
 it('취향 우선순위와 최대 3개',()=>{const r=ask('가족 추천');expect(r.recommendations).toHaveLength(3);expect(r.recommendations.slice(0,2).every(x=>x.event.tags.includes('가족'))).toBe(true);});
 it('초기화',()=>{expect(respond({message:'초기화',context:ask('천안 무료 추천').context}).context).toEqual(emptyContext());});
 it('결과 없음과 모르는 입력',()=>{expect(ask('서울 무료 추천').recommendations).toEqual([]);expect(ask('블라블라').message).toContain('이해하지');});
 it('예산과 날짜 경계',()=>{expect(ask('1만원 이하 추천').recommendations.every(x=>x.event.price<=10000)).toBe(true);expect(ask('다음 주말 추천').recommendations.every(x=>x.event.date>='2026-11-21')).toBe(true);expect(respond({message:'이번 주말 추천',context:emptyContext()},'2026-11-15').context.from).toBe('2026-11-14');});
 it('빈 질문 거절',()=>{expect(()=>ask(' ')).toThrow();});
});
