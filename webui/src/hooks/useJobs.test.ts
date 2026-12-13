import { QueryClient } from '@tanstack/react-query'
import { describe, expect, it } from 'vitest'
import { inspectKey, jobsKey } from './keys'
import { invalidateAfterEdit } from './useJobs'

describe('invalidateAfterEdit', () => {
  it('marks the history list and every inspected video stale', () => {
    const client = new QueryClient()
    client.setQueryData(jobsKey({ page: 1 }), { items: [] })
    client.setQueryData(inspectKey('https://youtu.be/abc'), { cached_job: { edited: false } })

    invalidateAfterEdit(client)

    expect(client.getQueryState(jobsKey({ page: 1 }))?.isInvalidated).toBe(true)
    expect(client.getQueryState(inspectKey('https://youtu.be/abc'))?.isInvalidated).toBe(true)
  })
})
