// @vitest-environment jsdom
import {it,expect,afterEach,vi} from 'vitest';
import {render,screen,fireEvent,waitFor,cleanup} from '@testing-library/react';
import {Chatbot} from './Chatbot';
afterEach(cleanup);
it('대화 후 조건 유지와 초기화',async()=>{render(<Chatbot/>);fireEvent.click(screen.getByText('천안 이번 주말 추천'));await screen.findByText('천안 어쿠스틱 나잇');fireEvent.click(screen.getByText('무료만'));await waitFor(()=>expect(screen.getByText(/0원 이하/)).toBeTruthy());fireEvent.click(screen.getByText('새 대화'));expect(screen.queryByText('천안 어쿠스틱 나잇')).toBeNull();});
it('실패 시 입력 보존과 재시도 가능',async()=>{render(<Chatbot adapter={{reply:vi.fn().mockRejectedValue(new Error('offline'))}}/>);fireEvent.change(screen.getByLabelText('행사 질문'),{target:{value:'전시 추천'}});fireEvent.click(screen.getByText('보내기 ↑'));await screen.findByRole('alert');expect((screen.getByLabelText('행사 질문') as HTMLInputElement).value).toBe('전시 추천');});
