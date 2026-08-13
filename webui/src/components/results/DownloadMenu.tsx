import { ChevronDownIcon, DownloadIcon } from 'lucide-react'
import type { OutputFormat, Track } from '@/api/types'
import { downloadUrl } from '@/api/jobs'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { languageBadge } from '@/lib/lang'

const FORMATS: OutputFormat[] = ['srt', 'vtt', 'txt']

interface Props {
  jobId: string
  tracks: Track[]
}

export function DownloadMenu({ jobId, tracks }: Props) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline">
          <DownloadIcon data-icon="inline-start" />
          Download
          <ChevronDownIcon data-icon="inline-end" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        {tracks.map((track, index) => (
          <DropdownMenuGroup key={track.id}>
            {index > 0 ? <DropdownMenuSeparator /> : null}
            <DropdownMenuLabel>
              {languageBadge(track.lang)} · {track.label}
            </DropdownMenuLabel>
            {FORMATS.map((format) => (
              <DropdownMenuItem key={format} asChild>
                {/* A real link so the browser honours Content-Disposition. */}
                <a href={downloadUrl(jobId, track.id, format)} download>
                  {format.toUpperCase()}
                </a>
              </DropdownMenuItem>
            ))}
          </DropdownMenuGroup>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
