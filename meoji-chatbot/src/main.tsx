import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { ServiceChat } from './service/ServiceChat';
import { PosterCollage } from './PosterCollage';
import './style.css';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <main className="demo">
      <section className="intro" aria-labelledby="hero-title">
        <PosterCollage />
        <div className="intro-copy">
          <span className="brand">meoji</span>
          <h1 id="hero-title">오늘 행사 뭐지?<br />고민될 땐 머지에서</h1>
          <p>전국 축제 · 전시 · 공연 · 체험을 한곳에서</p>
        </div>
      </section>
      <section id="chat" aria-label="머지 행사 추천">
        <div className="chat-shell">
          <span className="brand chat-brand">meoji</span>
          <ServiceChat />
        </div>
      </section>
    </main>
  </StrictMode>,
);
