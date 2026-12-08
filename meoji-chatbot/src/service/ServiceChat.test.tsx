// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { ServiceChat } from './ServiceChat';
import type { ChatApi, History, Reply } from './types';
afterEach(cleanup);
const reply:Reply={message:'등록 정보입니다.',context:{area:'천안'},recommendations:[],total:0,as_of:'2026-11-16T10:00:00+09:00',engine:'grounded-rules'};
function mockApi(){let h:History={context:{},version:0,exchanges:[]};return {history:vi.fn(async()=>h),status:vi.fn(async()=>({ready:true,event_count:1,engine:'grounded-rules',source:'meoji-db'})),send:vi.fn(async(text:string)=>{h={context:reply.context,version:1,exchanges:[{question:text,response:reply}]};return reply;}),clear:vi.fn(async()=>{h={context:{},version:2,exchanges:[]};})} satisfies ChatApi;}
it('server-backed send, history and deletion',async()=>{const api=mockApi();render(<ServiceChat api={api}/>);await screen.findByText(/행사 DB 연결/);fireEvent.change(screen.getByLabelText('행사 질문'),{target:{value:'천안 추천'}});fireEvent.click(screen.getByText('보내기 ↑'));await screen.findByText('등록 정보입니다.');expect(api.send).toHaveBeenCalledWith('천안 추천',expect.any(String));fireEvent.click(screen.getByText('대화 삭제'));await waitFor(()=>expect(screen.queryByText('등록 정보입니다.')).toBeNull());expect(api.clear).toHaveBeenCalledOnce();});
it('retry preserves request ID and input',async()=>{const api=mockApi();api.send.mockRejectedValueOnce(new Error('일시적 오류'));render(<ServiceChat api={api}/>);await screen.findByText(/행사 DB 연결/);fireEvent.change(screen.getByLabelText('행사 질문'),{target:{value:'무료 추천'}});fireEvent.click(screen.getByText('보내기 ↑'));await screen.findByRole('alert');expect((screen.getByLabelText('행사 질문') as HTMLInputElement).value).toBe('무료 추천');fireEvent.click(screen.getByText('보내기 ↑'));await screen.findByText('등록 정보입니다.');expect(api.send.mock.calls[0]).toEqual(api.send.mock.calls[1]);});
it('does not fabricate events when catalog is empty',async()=>{const api=mockApi();api.status.mockResolvedValue({ready:false,event_count:0,engine:'grounded-rules',source:'imported-catalog'});render(<ServiceChat api={api}/>);await screen.findByText(/현재 조회 가능한 행사가 없습니다/);expect(screen.queryAllByRole('article')).toHaveLength(0);});
it('restores history while catalog status is still pending', async () => {
 const api = mockApi();
 api.status.mockImplementation(() => new Promise(() => {}));
 api.history.mockResolvedValue({version:1,context:reply.context,exchanges:[{question:'이전 질문',response:reply}]});
 render(<ServiceChat api={api}/>);
 await screen.findByText('이전 질문');
 expect(api.status).toHaveBeenCalled();
});
it('shows the typed question in this tab although the server masks it', async () => {
 const api = mockApi();
 api.send.mockImplementation(async () => {
  api.history.mockResolvedValue({context:reply.context,version:1,exchanges:[{question:'행사 검색 요청',response:reply}]});
  return reply;
 });
 render(<ServiceChat api={api}/>);
 await screen.findByText(/행사 DB 연결/);
 fireEvent.change(screen.getByLabelText('행사 질문'),{target:{value:'부산 무료 전시'}});
 fireEvent.click(screen.getByText('보내기 ↑'));
 await screen.findByText('등록 정보입니다.');
 await waitFor(() => expect(api.history).toHaveBeenCalledTimes(2));
 expect(screen.getByText('부산 무료 전시')).toBeTruthy();
 expect(screen.queryByText('행사 검색 요청')).toBeNull();
});
it('scrolls the log to the start of a new answer', async () => {
 const scrollBy = vi.fn();
 const original = HTMLElement.prototype.scrollBy;
 HTMLElement.prototype.scrollBy = scrollBy as unknown as typeof HTMLElement.prototype.scrollBy;
 try {
  const api = mockApi();
  render(<ServiceChat api={api}/>);
  await screen.findByText(/행사 DB 연결/);
  fireEvent.change(screen.getByLabelText('행사 질문'),{target:{value:'천안 추천'}});
  fireEvent.click(screen.getByText('보내기 ↑'));
  await screen.findByText('등록 정보입니다.');
  await waitFor(() => expect(scrollBy).toHaveBeenCalledWith(expect.objectContaining({behavior:'smooth'})));
  expect(scrollBy.mock.instances[0]).toBe(screen.getByRole('log'));
 } finally {
  HTMLElement.prototype.scrollBy = original;
 }
});
it('keeps a successful reply visible if refreshing history fails', async () => {
 const api = mockApi();
 api.history.mockRejectedValueOnce(new Error('initial'));
 api.history.mockRejectedValueOnce(new Error('refresh'));
 render(<ServiceChat api={api}/>);
 await screen.findByRole('alert');
 fireEvent.change(screen.getByLabelText('행사 질문'),{target:{value:'천안 추천'}});
 fireEvent.click(screen.getByText('보내기 ↑'));
 await screen.findByText('등록 정보입니다.');
 await screen.findByText('답변은 받았지만 대화 기록을 새로 불러오지 못했어요.');
 expect(api.send).toHaveBeenCalledTimes(1);
});

