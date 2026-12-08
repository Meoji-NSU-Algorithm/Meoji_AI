import type { ChatAdapter, ChatResponse } from './types';
// 기존 api.post가 success/data 봉투 해제, 인증/갱신, 오류 처리를 담당합니다.
export interface ApiClient { post<T>(path: string, body?: unknown, opts?: {auth?: boolean}): Promise<T> }
export function createHttpAdapter(api: ApiClient): ChatAdapter {
 return {reply: async request => {
  const result = await api.post<ChatResponse>('/chat', request, {auth:false});
  if (!result || typeof result.message !== 'string' || !result.context || !Array.isArray(result.context.preferences) || !Array.isArray(result.recommendations)) throw new Error('챗봇 응답 형식이 올바르지 않습니다.');
  return result;
 }};
}
