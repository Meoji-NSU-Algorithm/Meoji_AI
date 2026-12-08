import {it,expect,vi} from 'vitest';
import {createHttpAdapter} from './httpAdapter';
import {emptyContext} from './types';
it('기존 API 클라이언트 계약 사용',async()=>{const response={message:'ok',context:emptyContext(),recommendations:[]};const post=vi.fn().mockResolvedValue(response);const req={message:'추천',context:emptyContext()};expect(await createHttpAdapter({post}).reply(req)).toEqual(response);expect(post).toHaveBeenCalledWith('/chat',req,{auth:false});});
it('잘못된 응답과 네트워크 실패 전달',async()=>{await expect(createHttpAdapter({post:vi.fn().mockResolvedValue({})}).reply({message:'추천',context:emptyContext()})).rejects.toThrow();await expect(createHttpAdapter({post:vi.fn().mockRejectedValue(new Error('offline'))}).reply({message:'추천',context:emptyContext()})).rejects.toThrow('offline');});
