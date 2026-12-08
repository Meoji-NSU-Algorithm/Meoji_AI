import { useAuth } from '../auth'
import { api } from '../api/client'
import { createMeojiChatApi } from './api'
import { ServiceChat } from './ServiceChat'

const chatApi = createMeojiChatApi(api)

export function TeamChat({ onEvent }: { onEvent: (id: string) => void }) {
  const { isLoggedIn, user, openLoginPrompt } = useAuth()

  if (!isLoggedIn || !user) {
    return (
      <div className="mj-chat mj-floating">
        <button className="mj-launch" onClick={openLoginPrompt}>
          <span aria-hidden="true">💬 </span>머지에게 물어보기 ↗
        </button>
      </div>
    )
  }

  return <ServiceChat key={user.id} api={chatApi} floating onEvent={onEvent} />
}
