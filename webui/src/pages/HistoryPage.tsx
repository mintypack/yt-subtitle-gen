import { useState } from 'react'
import { Link } from 'react-router'
import { SearchIcon } from 'lucide-react'
import { toast } from 'sonner'
import type { JobSummary } from '@/api/types'
import { JobCard } from '@/components/history/JobCard'
import { Button } from '@/components/ui/button'
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyTitle } from '@/components/ui/empty'
import { InputGroup, InputGroupAddon, InputGroupInput } from '@/components/ui/input-group'
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { useConfirmRegenerate } from '@/hooks/useConfirmRegenerate'
import { useCancelJob, useDeleteJob, useJobs, useRegenerateJob } from '@/hooks/useJobs'
import { useLanguages } from '@/hooks/useSettings'
import { dateGroup } from '@/lib/time'

const STATUSES = ['queued', 'running', 'done', 'failed', 'canceled']

/** Groups are emitted in list order, which the backend already returns newest first. */
function groupByDate(jobs: JobSummary[]): [string, JobSummary[]][] {
  const groups = new Map<string, JobSummary[]>()
  for (const job of jobs) {
    const key = dateGroup(job.created_at)
    const bucket = groups.get(key)
    if (bucket) bucket.push(job)
    else groups.set(key, [job])
  }
  return [...groups.entries()]
}

export function HistoryPage() {
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState('all')
  const [lang, setLang] = useState('all')

  const { data, isPending } = useJobs({
    q: query || undefined,
    status: status === 'all' ? undefined : status,
    lang: lang === 'all' ? undefined : lang,
  })
  const { data: languages } = useLanguages()

  const regenerate = useRegenerateJob()
  const { confirm, dialog } = useConfirmRegenerate()
  const remove = useDeleteJob()
  const cancel = useCancelJob()
  const busy = regenerate.isPending || remove.isPending || cancel.isPending
  const fail = (error: Error) => toast.error(error.message)

  const jobs = data?.items ?? []
  const filtered = query || status !== 'all' || lang !== 'all'

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-3xl font-semibold tracking-tight">History</h1>
        <p className="mt-2 max-w-prose text-muted-foreground">
          Past jobs are cached on the server, so reopening one is instant with no re-transcribing.
        </p>
      </div>

      <div className="flex flex-wrap gap-2">
        <InputGroup className="min-w-60 flex-1">
          <InputGroupAddon>
            <SearchIcon />
          </InputGroupAddon>
          <InputGroupInput
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search by title, channel, or language"
            aria-label="Search history"
          />
        </InputGroup>

        <Select value={status} onValueChange={setStatus}>
          <SelectTrigger className="w-40" aria-label="Filter by status">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              <SelectItem value="all">All statuses</SelectItem>
              {STATUSES.map((value) => (
                <SelectItem key={value} value={value} className="capitalize">
                  {value}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>

        <Select value={lang} onValueChange={setLang}>
          <SelectTrigger className="w-40" aria-label="Filter by language">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              <SelectItem value="all">All languages</SelectItem>
              {(languages ?? []).map((language) => (
                <SelectItem key={language.code} value={language.code}>
                  {language.name}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
      </div>

      {isPending ? (
        <div className="flex flex-col gap-3">
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-24 w-full" />
        </div>
      ) : jobs.length === 0 ? (
        <Empty className="border border-dashed border-border">
          <EmptyHeader>
            <EmptyTitle>{filtered ? 'No matching jobs' : 'No history yet'}</EmptyTitle>
            <EmptyDescription>
              {filtered
                ? 'Try a different search or clear the filters.'
                : "Subtitle a video and it'll show up here, cached and ready to reopen."}
            </EmptyDescription>
          </EmptyHeader>
          {!filtered ? (
            <EmptyContent>
              <Button asChild>
                <Link to="/">Start a new job</Link>
              </Button>
            </EmptyContent>
          ) : null}
        </Empty>
      ) : (
        groupByDate(jobs).map(([label, group]) => (
          <section key={label} className="flex flex-col gap-3">
            <h2 className="text-sm font-medium text-muted-foreground">{label}</h2>
            {group.map((job) => (
              <JobCard
                key={job.id}
                job={job}
                busy={busy}
                onRegenerate={(id) =>
                  confirm(job.edited, () => regenerate.mutate(id, { onError: fail }))
                }
                onDelete={(id) => remove.mutate(id, { onError: fail })}
                onCancel={(id) => cancel.mutate(id, { onError: fail })}
              />
            ))}
          </section>
        ))
      )}
      {dialog}
    </div>
  )
}
