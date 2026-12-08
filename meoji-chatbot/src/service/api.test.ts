import { expect, it, vi } from 'vitest';
import {createMeojiChatApi} from './api';
it('reuses authenticated Meoji client with server-side context',async()=>{const client={get:vi.fn(),post:vi.fn(),delete:vi.fn()};const api=createMeojiChatApi(client);await api.send('추천','request-123456789');expect(client.post).toHaveBeenCalledWith('/chat',{message:'추천',request_id:'request-123456789'});await api.history();expect(client.get).toHaveBeenCalledWith('/chat/history');await api.clear();expect(client.delete).toHaveBeenCalledWith('/chat/history');});
