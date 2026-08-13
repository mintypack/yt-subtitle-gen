import type { JobListParams } from '@/api/types'

/** Query keys in one place so hooks and cache writes never drift apart. */
export const jobKey = (id: string) => ['job', id] as const
export const jobsKey = (params?: JobListParams) =>
  params ? (['jobs', params] as const) : (['jobs'] as const)
export const inspectKey = (url: string) => ['inspect', url] as const
export const settingsKey = () => ['settings'] as const
export const modelsKey = () => ['models'] as const
export const languagesKey = () => ['languages'] as const
