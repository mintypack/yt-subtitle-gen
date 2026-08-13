import { Fragment } from 'react'
import { diffTokens } from '@/lib/diff'
import { splitHighlight } from '@/lib/search'

interface Props {
  text: string | undefined
  /** Same-language counterpart used for the word diff. */
  pair?: string
  query: string
  diff: boolean
}

/**
 * Renders one cue cell. Search highlighting wins over the diff highlight, so a
 * search never hides its own matches behind diff marks.
 */
export function CueText({ text, pair, query, diff }: Props) {
  if (!text) return <span className="text-muted-foreground italic">not available</span>

  if (query) {
    return (
      <>
        {splitHighlight(text, query).map((segment, index) =>
          segment.match ? (
            <mark
              key={index}
              className="rounded-sm bg-highlight-search px-0.5 text-highlight-search-foreground"
            >
              {segment.text}
            </mark>
          ) : (
            <Fragment key={index}>{segment.text}</Fragment>
          ),
        )}
      </>
    )
  }

  if (!diff || !pair) return <>{text}</>

  return (
    <>
      {diffTokens(text, pair).map((token, index) => (
        <Fragment key={index}>
          {index > 0 ? ' ' : ''}
          {token.changed ? (
            <mark className="rounded-sm bg-highlight-diff px-0.5 text-highlight-diff-foreground">
              {token.text}
            </mark>
          ) : (
            token.text
          )}
        </Fragment>
      ))}
    </>
  )
}
