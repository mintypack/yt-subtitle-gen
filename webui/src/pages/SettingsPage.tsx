import { SettingsForm } from '@/components/settings/SettingsForm'
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from '@/components/ui/empty'
import { Skeleton } from '@/components/ui/skeleton'
import { useSettings } from '@/hooks/useSettings'

export function SettingsPage() {
  const { data: settings, isPending, isError, error } = useSettings()

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-3xl font-semibold tracking-tight">Settings</h1>
        <p className="mt-2 max-w-prose text-muted-foreground">
          Everything runs on this machine. The API key is stored on the backend and never sent
          back to the browser.
        </p>
      </div>

      {isPending ? (
        <div className="flex flex-col gap-4">
          <Skeleton className="h-64 w-full" />
          <Skeleton className="h-80 w-full" />
        </div>
      ) : isError ? (
        <Empty>
          <EmptyHeader>
            <EmptyTitle>Could not load settings</EmptyTitle>
            <EmptyDescription>{error.message}</EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : (
        <SettingsForm settings={settings} />
      )}
    </div>
  )
}
