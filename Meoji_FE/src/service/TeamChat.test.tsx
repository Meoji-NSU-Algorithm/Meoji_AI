import { render, screen, waitFor, cleanup, fireEvent } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { http } from 'msw'
import { server } from '../mocks/server'
import { ok } from '../mocks/handlers'
import { tokenStorage } from '../auth/tokenStorage'
import { TeamChat } from './TeamChat'

const auth = vi.hoisted(() => ({ openLoginPrompt: vi.fn(), isLoggedIn: false, user: null as null | { id: number } }))
vi.mock('../auth', () => ({ useAuth: () => auth }))

afterEach(() => {
  cleanup()
  auth.isLoggedIn = false
  auth.user = null
})

it('offers login before requesting authenticated chat', async () => {
  const requests: string[] = []
  server.use(
    http.get('*/api/chat/history', ({ request }) => {
      requests.push(request.headers.get('authorization') ?? '')
      return ok({ context: {}, version: 0, exchanges: [] })
    }),
    http.get('*/api/chat/status', ({ request }) => {
      requests.push(request.headers.get('authorization') ?? '')
      return ok({ ready: true, event_count: 72, ai_status: 'disabled' })
    }),
  )
  const { rerender } = render(<TeamChat onEvent={vi.fn()} />)
  expect(screen.getByRole('button', { name: /머지에게 물어보기/ })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: /머지에게 물어보기/ }))
  expect(auth.openLoginPrompt).toHaveBeenCalledOnce()
  expect(requests).toHaveLength(0)

  tokenStorage.setTokens({ access_token: 'team-access', refresh_token: 'team-refresh' })
  auth.isLoggedIn = true
  auth.user = { id: 1 }
  rerender(<TeamChat onEvent={vi.fn()} />)
  await waitFor(() => expect(requests).toHaveLength(2))
  expect(requests).toEqual(['Bearer team-access', 'Bearer team-access'])
  expect(screen.getByRole('button', { name: /머지에게 물어보기/ })).toBeInTheDocument()

  auth.isLoggedIn = false
  auth.user = null
  rerender(<TeamChat onEvent={vi.fn()} />)
  expect(screen.getByRole('button', { name: /머지에게 물어보기/ })).toBeInTheDocument()
})
