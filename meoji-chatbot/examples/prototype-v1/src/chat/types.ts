export type Category = '음악' | '전시' | '체험' | '축제';
export interface Event { id: string; title: string; area: string; category: Category; date: string; price: number; indoor: boolean; tags: string[]; description: string }
export interface Context { area?: string; category?: Category; maxPrice?: number; indoor?: boolean; from?: string; to?: string; preferences: string[] }
export interface ChatRequest { message: string; context: Context }
export interface Recommendation { event: Event; reasons: string[] }
export interface ChatResponse { message: string; context: Context; recommendations: Recommendation[] }
export interface ChatAdapter { reply(request: ChatRequest): Promise<ChatResponse> }
export const emptyContext = (): Context => ({ preferences: [] });
