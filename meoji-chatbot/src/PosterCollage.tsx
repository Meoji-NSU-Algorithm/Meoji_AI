import { useEffect, useState } from 'react';

interface Poster { title: string; category?: string; image_url?: string }
const fallback: Poster[] = ['축제', '전시', '공연', '체험', '가족 나들이', '문화 행사'].map(title => ({ title }));

export function PosterCollage() {
  const [posters, setPosters] = useState(fallback);

  useEffect(() => {
    const controller = new AbortController();
    fetch('/api/events/monthly-top?size=12', { signal: controller.signal })
      .then(response => response.ok ? response.json() : null)
      .then(payload => {
        const events = payload?.data?.events;
        if (Array.isArray(events) && events.length && !controller.signal.aborted) {
          setPosters(events.slice(0, 12));
        }
      })
      .catch(() => {});
    return () => controller.abort();
  }, []);

  const tiles = Array.from({ length: 12 }, (_, index) => posters[index % posters.length]);
  return (
    <div className="poster-window" aria-hidden="true">
      <div className="poster-grid">
        {[0, 1, 2].map(column => (
          <div className="poster-column" key={column}>
            {tiles.filter((_, index) => index % 3 === column).map((event, index) => (
              <div className="poster-tile" key={index}>
                {event.image_url && /^https?:\/\//i.test(event.image_url) &&
                  <img src={event.image_url} alt="" loading="lazy" onError={e => { e.currentTarget.hidden = true; }} />}
                <div className="poster-caption">
                  <small>{event.category || 'meoji'}</small>
                  <strong>{event.title}</strong>
                </div>
              </div>
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}
