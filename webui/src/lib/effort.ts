import type { ModelInfo, ReasoningEffort } from '@/api/types'

const ALL: ReasoningEffort[] = ['default', 'none', 'minimal', 'low', 'medium', 'high', 'xhigh']

/**
 * The reasoning efforts worth offering for a model. A model missing from the
 * provider's list gets every option; one with no reasoning gets only the default.
 */
export function effortOptions(model: ModelInfo | undefined): ReasoningEffort[] {
  if (!model) return ALL
  if (!model.efforts) return ['default']
  const supported = new Set(model.efforts)
  return ALL.filter(
    (effort) =>
      effort === 'default' ||
      (supported.has(effort) && !(effort === 'none' && model.effort_required)),
  )
}

/** The effort to keep after switching models: unchanged if supported, else the default. */
export function effortForModel(
  effort: ReasoningEffort,
  model: ModelInfo | undefined,
): ReasoningEffort {
  return effortOptions(model).includes(effort) ? effort : 'default'
}
