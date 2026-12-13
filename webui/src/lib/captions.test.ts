import { describe, expect, it } from 'vitest'
import type { CaptionTrack } from '@/api/types'
import { defaultCaptionLang } from './captions'

const manual = (lang: string): CaptionTrack => ({ lang, kind: 'manual' })
const auto = (lang: string): CaptionTrack => ({ lang, kind: 'auto' })

describe('defaultCaptionLang', () => {
  it('prefers the caption in the audio language', () => {
    expect(defaultCaptionLang([manual('en'), auto('ja')], 'ja')).toBe('ja')
  })

  it('matches a regional variant of the audio language', () => {
    expect(defaultCaptionLang([manual('en'), manual('zh-Hans')], 'zh')).toBe('zh-Hans')
  })

  it('falls back to the first manual caption', () => {
    expect(defaultCaptionLang([auto('ja'), manual('ko'), manual('en')], 'fr')).toBe('ko')
  })

  it('takes an auto caption when nothing else is published', () => {
    expect(defaultCaptionLang([auto('ja')], 'fr')).toBe('ja')
  })

  it('is null when the video has no captions', () => {
    expect(defaultCaptionLang([], 'ja')).toBeNull()
  })
})
