import { Outlet } from 'react-router'
import { AppHeader } from './AppHeader'

export function AppLayout() {
  return (
    <div className="min-h-dvh bg-background">
      <AppHeader />
      <main className="mx-auto max-w-6xl px-6 py-8">
        <Outlet />
      </main>
    </div>
  )
}
