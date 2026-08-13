/** Language code to display name, falling back to the raw code. */

const display = new Intl.DisplayNames(undefined, { type: 'language', fallback: 'code' })

export function languageName(code: string | null | undefined): string {
  if (!code) return 'Unknown'
  if (code === 'auto') return 'Auto-detect'
  try {
    return display.of(code) ?? code
  } catch {
    return code
  }
}

export function languageBadge(code: string | null | undefined): string {
  return (code ?? '??').toUpperCase()
}
