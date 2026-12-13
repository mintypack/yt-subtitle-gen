import { describe, expect, it } from 'vitest'
import { isYouTubeUrl, watchUrl } from './youtube'

describe('isYouTubeUrl', () => {
  it.each([
    'https://www.youtube.com/watch?v=dQw4w9WgXcQ',
    'https://youtube.com/watch?v=dQw4w9WgXcQ&t=30',
    'https://m.youtube.com/watch?v=dQw4w9WgXcQ',
    'https://youtu.be/dQw4w9WgXcQ',
    'https://www.youtube.com/shorts/abc123',
    'https://www.youtube.com/live/abc123',
    '  https://youtu.be/dQw4w9WgXcQ  ',
  ])('accepts %s', (url) => {
    expect(isYouTubeUrl(url)).toBe(true)
  })

  it.each([
    '',
    'not a url',
    'https://vimeo.com/12345',
    'https://www.youtube.com/watch',
    'https://youtu.be/',
    'https://notyoutube.com/watch?v=dQw4w9WgXcQ',
  ])('rejects %s', (url) => {
    expect(isYouTubeUrl(url)).toBe(false)
  })
})

describe('watchUrl', () => {
  it('builds the watch page link for a video id', () => {
    expect(watchUrl('0ZeYU3wL7Eg')).toBe('https://www.youtube.com/watch?v=0ZeYU3wL7Eg')
  })
})
