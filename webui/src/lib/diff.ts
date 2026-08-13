/**
 * Word-level diff between two versions of the same line, ported from the wireframe.
 * LCS over case- and punctuation-normalised tokens, so "Hey," matches "hey".
 */

function normalize(word: string): string {
  return word.toLowerCase().replace(/[^\p{L}\p{N}]/gu, '')
}

/**
 * For each word in `a`, whether it also appears in `b` along the longest common
 * subsequence. Words marked false are the differences worth highlighting.
 */
export function diffMask(a: string[], b: string[]): boolean[] {
  const left = a.map(normalize)
  const right = b.map(normalize)
  const m = left.length
  const n = right.length

  // dp[i][j] = LCS length of left[i:] and right[j:].
  const dp: number[][] = Array.from({ length: m + 1 }, () => new Array<number>(n + 1).fill(0))
  for (let i = m - 1; i >= 0; i--) {
    for (let j = n - 1; j >= 0; j--) {
      dp[i][j] =
        left[i] === right[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1])
    }
  }

  const same = new Array<boolean>(m).fill(false)
  let i = 0
  let j = 0
  while (i < m && j < n) {
    if (left[i] === right[j]) {
      same[i] = true
      i++
      j++
    } else if (dp[i + 1][j] >= dp[i][j + 1]) {
      i++
    } else {
      j++
    }
  }
  return same
}

export interface Token {
  text: string
  changed: boolean
}

/** Split `text` into words tagged with whether they differ from `against`. */
export function diffTokens(text: string, against: string | undefined): Token[] {
  const words = text.split(/\s+/).filter(Boolean)
  if (!against) return words.map((word) => ({ text: word, changed: false }))
  const same = diffMask(words, against.split(/\s+/).filter(Boolean))
  return words.map((word, index) => ({ text: word, changed: !same[index] }))
}
