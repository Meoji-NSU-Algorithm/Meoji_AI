import type { ChatApi, History, Reply, Status } from './types';

async function request<T>(path:string, method='GET', body?:unknown):Promise<T> {
  const controller = new AbortController();
  const timer = window.setTimeout(()=>controller.abort(),method === 'POST' ? 65000 : 15000);
  try {
    const response=await fetch(`/api/chat${path}`,{method,credentials:'same-origin',signal:controller.signal,
      headers:body?{'Content-Type':'application/json'}:undefined,body:body?JSON.stringify(body):undefined});
    const payload=await response.json().catch(()=>null);
    if(!response.ok||payload?.success!==true) throw new Error(payload?.message||'서버에 연결하지 못했습니다. 서버 실행 상태를 확인해 주세요.');
    return payload.data as T;
  } catch(e) {
    if(e instanceof Error && e.name==='AbortError') throw new Error('응답 시간이 초과됐어요. 다시 보내면 같은 요청을 중복 저장하지 않습니다.');
    throw e;
  } finally { window.clearTimeout(timer); }
}
export const standaloneApi:ChatApi = {
  history:()=>request<History>('/history'), status:()=>request<Status>('/status'),
  send:(message,request_id)=>request<Reply>('','POST',{message,request_id}),clear:()=>request('/history','DELETE'),
};

// Uses the existing Meoji API client: JWT, refresh and envelope parsing are not duplicated.
interface ExistingApi { get<T>(path:string):Promise<T>; post<T>(path:string,body?:unknown):Promise<T>; delete<T>(path:string):Promise<T> }
export function createMeojiChatApi(api:ExistingApi):ChatApi {
  return {history:()=>api.get<History>('/chat/history'),status:()=>api.get<Status>('/chat/status'),
    send:(message,request_id)=>api.post<Reply>('/chat',{message,request_id}),clear:()=>api.delete('/chat/history')};
}
