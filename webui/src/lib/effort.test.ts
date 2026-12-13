import { describe, expect, it } from 'vitest'
import type { ModelInfo } from '@/api/types'
import { effortForModel, effortOptions } from './effort'

const model = (over: Partial<ModelInfo>): ModelInfo => ({
  id: 'm',
  name: null,
  efforts: null,
  effort_required: false,
  default_effort: null,
  max_output: null,
  context_length: null,
  ...over,
})

describe('effortOptions', () => {
  it('offers every effort when the model is not in the list', () => {
    expect(effortOptions(undefined)).toEqual([
      'default',
      'none',
      'minimal',
      'low',
      'medium',
      'high',
      'xhigh',
    ])
  })

  it('offers only the default for a model that does not reason', () => {
    expect(effortOptions(model({ efforts: null }))).toEqual(['default'])
  })

  it('keeps the known efforts the model supports, in order', () => {
    expect(effortOptions(model({ efforts: ['high', 'xhigh', 'low'] }))).toEqual([
      'default',
      'low',
      'high',
      'xhigh',
    ])
  })

  it('drops none when the model always reasons', () => {
    expect(effortOptions(model({ efforts: ['none', 'low'], effort_required: true }))).toEqual([
      'default',
      'low',
    ])
  })
})

describe('effortForModel', () => {
  it('keeps an effort the new model supports', () => {
    expect(effortForModel('high', model({ efforts: ['low', 'high'] }))).toBe('high')
  })

  it('falls back to the default when the new model lacks the effort', () => {
    expect(effortForModel('high', model({ efforts: null }))).toBe('default')
    expect(effortForModel('none', model({ efforts: ['none'], effort_required: true }))).toBe(
      'default',
    )
  })
})
