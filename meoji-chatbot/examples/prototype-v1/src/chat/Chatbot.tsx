import { useEffect, useRef, useState } from 'react';
import { localAdapter } from './localAdapter';
import { emptyContext, type ChatAdapter, type ChatResponse } from './types';
import './chatbot.css';
type Message = {role:'user'|'assistant'; text:string; recommendations?:ChatResponse['recommendations']};
export function Chatbot({adapter=localAdapter, floating=false}: {adapter?:ChatAdapter;floating?:boolean}) {
 const [open,setOpen]=useState(!floating);
 const [messages,setMessages]=useState<Message[]>([{role:'assistant',text:'어떤 하루를 보내고 싶나요? 지역과 취향을 알려 주시면 샘플 행사 3개를 추천해 드릴게요.'}]);
 const [context,setContext]=useState(emptyContext); const [input,setInput]=useState(''); const [busy,setBusy]=useState(false); const [error,setError]=useState('');
 const lock=useRef(false); const bottom=useRef<HTMLDivElement>(null); const inputRef=useRef<HTMLInputElement>(null);
 useEffect(()=>{bottom.current?.scrollIntoView?.({behavior:'smooth',block:'nearest'});},[messages,busy]);
 useEffect(()=>{if(open) inputRef.current?.focus();},[open]);
 async function send(text=input) { if(!text.trim()||lock.current)return;lock.current=true;setBusy(true);setError('');
 try {const reply=await adapter.reply({message:text.trim(),context});setMessages(m=>[...m,{role:'user',text:text.trim()},{role:'assistant',text:reply.message,recommendations:reply.recommendations}]);setContext(reply.context);setInput('');}
 catch {setError('응답을 받지 못했어요. 입력을 확인하고 다시 보내 주세요.');setInput(text);}
 finally {lock.current=false;setBusy(false);inputRef.current?.focus();}}
 return <div className={`meoji-chat ${floating?'meoji-floating':''}`}>
 {floating&&<button className="meoji-launch" aria-expanded={open} aria-controls="meoji-panel" onClick={()=>setOpen(!open)}>{open?'닫기':'머지에게 물어보기 ↗'}</button>}
 {open&&<section id="meoji-panel" className="meoji-panel" aria-label="머지 행사 추천 챗봇" onKeyDown={e=>{if(e.key==='Escape'&&floating)setOpen(false);}}>
 <header><div><small>MEOJI GUIDE</small><h2>취향을 따라, 머지</h2></div><button disabled={busy} onClick={()=>{setContext(emptyContext());setMessages([{role:'assistant',text:'새 대화를 시작했어요. 원하는 조건을 알려 주세요.'}]);setError('');setInput('');}}>새 대화</button></header>
 <p className="meoji-notice">샘플 데이터 · 실제 개최 정보 아님 · 기준일 2026.11.12</p>
 <div className="meoji-context">{[context.area,context.category,context.maxPrice!==undefined?`${context.maxPrice.toLocaleString()}원 이하`:null,context.indoor!==undefined?(context.indoor?'실내':'야외'):null,context.from?`${context.from} ~ ${context.to}`:null,...context.preferences].filter(Boolean).join(' · ')||'아직 선택한 조건이 없어요'}</div>
 <div className="meoji-log" role="log" aria-live="polite" aria-busy={busy}>{messages.map((m,i)=><div key={i} className={`meoji-message ${m.role}`}><small>{m.role==='user'?'나':'머지'}</small><p>{m.text}</p>{m.recommendations?.map(({event:e,reasons})=><article key={e.id}><small>{e.category} · {e.area} · {e.indoor?'실내':'야외'}</small><h3>{e.title}</h3><p>{e.description}</p><strong>{e.date} · {e.price?`${e.price.toLocaleString()}원`:'무료'}</strong><p className="meoji-reason">{reasons.join(' · ')}</p></article>)}</div>)}{busy&&<p>행사를 고르고 있어요…</p>}<div ref={bottom}/></div>
 <div className="meoji-prompts">{['천안 이번 주말 추천','무료만','실내로','데이트 추천','가격 무관'].map(t=><button disabled={busy} key={t} onClick={()=>void send(t)}>{t}</button>)}</div>
 {error&&<p role="alert">{error}</p>}
 <form onSubmit={e=>{e.preventDefault();void send();}}><label className="meoji-sr" htmlFor="meoji-input">행사 질문</label><input ref={inputRef} id="meoji-input" value={input} maxLength={500} onChange={e=>setInput(e.target.value)} placeholder="예: 천안에서 데이트하기 좋은 전시"/><button disabled={busy||!input.trim()} type="submit">보내기 ↑</button></form>
 <footer>조건은 다음 질문에도 이어져요. “초기화”로 다시 시작하세요.</footer>
 </section>}</div>;
}
