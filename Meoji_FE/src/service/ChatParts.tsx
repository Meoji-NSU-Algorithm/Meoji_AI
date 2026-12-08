import type { RefObject } from 'react';
import type { Reply, Status } from './types';

export function EventCards({ reply, onEvent }: { reply: Reply; onEvent?: (id: string) => void }) {
  return reply.recommendations.map(({ event, reasons }, index) => {
    const officialUrl = /^https?:\/\//i.test(event.homepage_url) ? event.homepage_url : undefined;
    const price = event.is_free === true ? '무료'
      : event.price !== null ? `${event.price.toLocaleString()}원부터` : '요금 확인 필요';
    return (
      <article key={event.id} className="mj-card">
        <small>{index + 1} · {event.category || '행사'} · {event.area}</small>
        <h3>{event.title}</h3>
        <p>{event.start_date} ~ {event.end_date}</p>
        <p>{event.venue || '장소 확인 필요'}</p>
        <strong>{price}</strong>
        <p className="mj-reasons">{reasons.join(' · ')}</p>
        <details>
          <summary>등록 정보 자세히</summary>
          <p>{event.description || '등록된 소개가 없습니다.'}</p>
          <p>{event.address}</p>
          <p>{event.fee_text}</p>
          <small>출처: {event.source} {event.updated_at && `· 갱신 ${event.updated_at}`}</small>
        </details>
        <div className="mj-actions">
          {onEvent && <button onClick={() => onEvent(event.id)}>행사 상세 보기 ↗</button>}
          {officialUrl && <a href={officialUrl} target="_blank" rel="noopener noreferrer">공식 안내 ↗</a>}
        </div>
      </article>
    );
  });
}

export function ConnectionStatus({ status, loading, busy, reload }: {
  status: Status | null; loading: boolean; busy: boolean; reload: () => void;
}) {
  const text = loading ? '서비스 연결 중'
    : status?.ready ? `행사 DB 연결 · 진행 중·예정 ${status.event_count.toLocaleString()}개`
    : status ? '현재 조회 가능한 행사가 없습니다' : '서버 연결 확인 필요';
  const ai = status?.ai_status;
  const aiText = ai === 'available' ? 'AI 연결됨 · 모델 설치 확인'
    : ai === 'missing' ? 'AI 모델 미설치'
    : ai === 'unreachable' ? 'AI 연결 실패'
    : ai === 'disabled' ? 'AI 사용 안 함' : 'AI 상태 미확인';
  return (
    <div className="mj-status">
      <span className={status?.ready ? 'ready' : ''} />
      <div>{text}<br />{aiText}</div>
      <button disabled={busy || loading} onClick={reload}>새로고침</button>
    </div>
  );
}

export function ChatInput({ value, disabled, field, setValue, send }: {
  value: string; disabled: boolean; field: RefObject<HTMLInputElement | null>;
  setValue: (value: string) => void; send: () => void;
}) {
  return (
    <form onSubmit={event => { event.preventDefault(); send(); }}>
      <label htmlFor="mj-question" className="mj-sr">행사 질문</label>
      <input ref={field} id="mj-question" disabled={disabled} maxLength={500} value={value}
        onChange={event => setValue(event.target.value)} placeholder="천안에서 이번 주말에 볼 공연 찾아줘" />
      <button disabled={disabled || !value.trim()}>보내기 ↑</button>
    </form>
  );
}
