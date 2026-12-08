import type { Event } from './types';
// 가상의 시연 데이터: 실제 개최 정보가 아닙니다.
export const events: Event[] = [
 {id:'demo-1',title:'천안 어쿠스틱 나잇',area:'천안',category:'음악',date:'2026-11-14',price:0,indoor:true,tags:['데이트','잔잔한'],description:'작은 공간에서 즐기는 어쿠스틱 공연.'},
 {id:'demo-2',title:'색으로 만나는 주말',area:'천안',category:'전시',date:'2026-11-15',price:5000,indoor:true,tags:['혼자','데이트'],description:'지역 작가들의 회화와 이야기를 만나는 전시.'},
 {id:'demo-3',title:'가족 도자기 공방',area:'천안',category:'체험',date:'2026-11-14',price:15000,indoor:true,tags:['가족','아이'],description:'흙을 빚어 나만의 작은 그릇을 만드는 시간.'},
 {id:'demo-4',title:'가을 공원 마켓',area:'천안',category:'축제',date:'2026-11-15',price:0,indoor:false,tags:['가족','아이','활기찬'],description:'공원에서 즐기는 작은 마켓과 거리 공연.'},
 {id:'demo-5',title:'아산 재즈 라운지',area:'아산',category:'음악',date:'2026-11-14',price:10000,indoor:true,tags:['데이트','잔잔한'],description:'주말 저녁을 채우는 재즈 트리오.'},
 {id:'demo-6',title:'아산 빛 산책',area:'아산',category:'전시',date:'2026-11-21',price:0,indoor:false,tags:['데이트','혼자'],description:'빛을 따라 걷는 야외 설치 작품 전시.'},
 {id:'demo-7',title:'천안 드로잉 모임',area:'천안',category:'체험',date:'2026-11-21',price:8000,indoor:true,tags:['혼자','잔잔한'],description:'초보자도 함께하는 주말 드로잉.'},
 {id:'demo-8',title:'서울 인디 스테이지',area:'서울',category:'음악',date:'2026-11-15',price:20000,indoor:false,tags:['친구','활기찬'],description:'친구와 함께 즐기는 인디 밴드 무대.'}
];
