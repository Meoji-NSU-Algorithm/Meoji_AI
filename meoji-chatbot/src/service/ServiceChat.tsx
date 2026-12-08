import { useEffect, useRef, useState } from 'react';
import type { ChatApi, History, Reply, Status } from './types';
import { standaloneApi } from './api';
import './service.css';
import { EventCards, ConnectionStatus, ChatInput } from './ChatParts';

const empty = ():History=>({context:{},version:0,exchanges:[]});
// The server keeps only a fingerprint of each question, so the text is remembered in this tab only.
const replyKey = (reply:Reply)=>`${reply.as_of}|${reply.message}`;

export function ServiceChat({api=standaloneApi,floating=false,onEvent}:{api?:ChatApi;floating?:boolean;onEvent?:(id:string)=>void}) {
 const [open,setOpen]=useState(!floating), [history,setHistory]=useState<History>(empty), [status,setStatus]=useState<Status|null>(null);
 const [input,setInput]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false),[loading,setLoading]=useState(true);
 const lock=useRef(false), retry=useRef<{text:string;id:string}|null>(null), bottom=useRef<HTMLDivElement>(null), field=useRef<HTMLInputElement>(null);
 const generation=useRef(0), asked=useRef(new Map<string,string>()), log=useRef<HTMLDivElement>(null), lastAnswer=useRef<HTMLDivElement>(null);
 const exchanges=history.exchanges, latest=exchanges.length?replyKey(exchanges[exchanges.length-1].response):'';
 function load(epoch: number) {
  const isCurrent = () => epoch === generation.current;
  const reportError = (error: unknown) => {
   if (isCurrent()) setError(error instanceof Error ? error.message : '연결 오류');
  };
  void api.history()
   .then(records => { if (isCurrent()) setHistory(records); })
   .catch(reportError)
   .finally(() => { if (isCurrent()) setLoading(false); });
  void api.status()
   .then(catalog => { if (isCurrent()) setStatus(catalog); })
   .catch(error => {
    if (isCurrent()) setStatus(null);
    reportError(error);
   });
 }
 useEffect(() => {
  const epoch = ++generation.current;
  setLoading(true); setHistory(empty()); setStatus(null); setError('');
  load(epoch);
  return () => { generation.current++; };
 }, [api]);
 // While waiting, show the progress line at the bottom.
 useEffect(()=>{if(busy)bottom.current?.scrollIntoView?.({block:'nearest',behavior:'smooth'});},[busy]);
 // When a new answer lands, scroll the log to its first line so the reply text is read before the cards.
 useEffect(()=>{
  const box=log.current, answer=lastAnswer.current;
  if(!box||!answer||!latest)return;
  const offset=answer.getBoundingClientRect().top-box.getBoundingClientRect().top-8;
  if(typeof box.scrollBy==='function')box.scrollBy({top:offset,behavior:'smooth'});else box.scrollTop+=offset;
 },[latest]);
 useEffect(()=>{if(open)field.current?.focus();},[open]);
 function reload() {
  if (lock.current) return;
  setLoading(true); setError('');
  load(++generation.current);
 }
 async function send(text=input){
  text=text.trim();if(!text||lock.current||loading)return;
  lock.current=true;setBusy(true);setError('');const epoch=generation.current;
  const attempt=retry.current?.text===text?retry.current:{text,id:crypto.randomUUID()};retry.current=attempt;
  try { const reply=await api.send(text,attempt.id);if(epoch!==generation.current)return;
   asked.current.set(replyKey(reply),text);
   setHistory(previous => ({
    ...previous, context: reply.context,
    exchanges: [...previous.exchanges, {question: text, response: reply}].slice(-30),
   }));
   setInput('');retry.current=null;
   try {
    const next = await api.history();
    if (epoch === generation.current) setHistory(next);
   } catch {
    if (epoch === generation.current) setError('답변은 받았지만 대화 기록을 새로 불러오지 못했어요.');
   }
  }catch(e){if(epoch===generation.current){setError(e instanceof Error?e.message:'응답을 받지 못했어요. 다시 보내 주세요.');setInput(text);}}
  finally{lock.current=false;setBusy(false);}
 }
 async function clear(){if(lock.current||loading)return;lock.current=true;setBusy(true);setError('');try{await api.clear();asked.current.clear();setHistory(empty());retry.current=null;setInput('');}catch(e){setError(e instanceof Error?e.message:'삭제하지 못했어요.');}finally{lock.current=false;setBusy(false);}}
 const c=history.context;
 return <div className={`mj-chat ${floating?'mj-floating':''}`}>
 {floating&&<button className="mj-launch" aria-expanded={open} aria-controls="mj-chat-panel" onClick={()=>setOpen(!open)}>{open?'머지 닫기':'머지에게 물어보기 ↗'}</button>}
 {open&&<section id="mj-chat-panel" className="mj-panel" aria-label="머지 행사 안내" onKeyDown={e=>{if(e.key==='Escape'&&floating)setOpen(false);}}>
 <header><div><small>MEOJI · EVENT CONCIERGE</small><h2>어떤 하루를 찾고 있나요?</h2></div><button disabled={busy||loading} onClick={()=>void clear()} title="저장된 대화와 취향을 삭제합니다">대화 삭제</button></header>
 <ConnectionStatus status={status} loading={loading} busy={busy} reload={() => void reload()} />
 <div className="mj-context">{[...(c.areas || (c.area ? [c.area] : [])),c.category,c.exclude_category?`${c.exclude_category} 제외`:null,c.max_price!==undefined?`${c.max_price.toLocaleString()}원 이하`:null,c.indoor!==undefined?(c.indoor?'실내':'야외'):null,c.from?`${c.from} ~ ${c.to}`:null,...(c.preferences||[]),c.use_bookmarks?'찜 기반':null].filter(Boolean).join(' · ')||'지역, 날짜, 취향을 알려 주세요.'}</div>
 <div className="mj-log" ref={log} role="log" aria-live="polite" aria-busy={busy}>
 {!history.exchanges.length&&<div className="mj-welcome"><span>✳</span><h3>좋아하는 것에서 시작해요.</h3><p>등록된 행사 정보에서 조건에 맞는 선택지를 찾아드려요. “무료만”, “다른 행사”, “1번 자세히”로 이어서 물어보세요.</p>{status&&!status.ready&&<p className="mj-empty">행사 수집 데이터가 연결되면 추천이 가능합니다. 가상의 행사로 대체하지 않습니다.</p>}</div>}
 {exchanges.map((exchange,i)=><div key={i}><p className="mj-question">{asked.current.get(replyKey(exchange.response))??exchange.question}</p><div className="mj-answer" ref={i===exchanges.length-1?lastAnswer:undefined}><small>머지</small><p>{exchange.response.message}</p>{exchange.response.notice&&<p className="mj-empty">{exchange.response.notice}</p>}{<EventCards reply={exchange.response} onEvent={onEvent} />}<small className="mj-time">조회 {exchange.response.as_of.slice(0,16).replace('T',' ')}</small></div></div>)}
 {busy&&<p>요청을 처리하고 있어요…</p>}<div ref={bottom}/></div>
 <div className="mj-prompts">{['천안 이번 주말 추천','무료만','데이트 추천','다른 행사','가격 무관'].map(t=><button disabled={busy||loading} key={t} onClick={()=>void send(t)}>{t}</button>)}</div>
 {error&&<p role="alert" className="mj-error">{error}</p>}
 <ChatInput value={input} disabled={busy || loading} field={field} setValue={setInput} send={() => void send()} />
 <footer>대화는 서버에 최근 30회 저장됩니다. 30일 지난 기록은 조회되지 않으며, 대화 삭제로 바로 지울 수 있어요.<br/>조건·태그 기반 추천이며, 요금과 일정은 공식 안내를 확인해 주세요.</footer>
 </section>}</div>;
}
