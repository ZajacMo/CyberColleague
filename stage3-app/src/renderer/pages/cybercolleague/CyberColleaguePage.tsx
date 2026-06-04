import { Button, Input } from '@cherrystudio/ui'
import { Navbar, NavbarCenter } from '@renderer/components/app/Navbar'
import type { FC } from 'react'
import { useEffect, useState } from 'react'

type ChecklistSlot = {
  key: string
  description: string
  status: string
  value?: unknown
}

type Checklist = {
  goal: string
  slots: ChecklistSlot[]
}

type StartTaskResult = {
  checklist?: Checklist
}

type PingResult = {
  pong?: boolean
}

function getErrorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}

const CyberColleaguePage: FC = () => {
  const [goal, setGoal] = useState('')
  const [pingStatus, setPingStatus] = useState('checking')
  const [checklist, setChecklist] = useState<Checklist | null>(null)
  const [error, setError] = useState('')
  const [isStarting, setIsStarting] = useState(false)

  useEffect(() => {
    let disposed = false

    async function ping() {
      try {
        const result = (await window.api.cyberColleague.request('ping', {})) as PingResult
        if (!disposed) {
          setPingStatus(result.pong ? 'connected' : 'failed')
        }
      } catch (error) {
        if (!disposed) {
          setPingStatus(`failed: ${getErrorMessage(error)}`)
        }
      }
    }

    void ping()

    return () => {
      disposed = true
    }
  }, [])

  const handleStartTask = async () => {
    setError('')
    setIsStarting(true)

    try {
      const result = (await window.api.cyberColleague.request('start_task', { goal })) as StartTaskResult
      setChecklist(result.checklist ?? null)
    } catch (error) {
      setError(getErrorMessage(error))
    } finally {
      setIsStarting(false)
    }
  }

  return (
    <div className="flex h-[calc(100vh_-_var(--navbar-height))] flex-1 flex-col bg-background text-foreground">
      <Navbar>
        <NavbarCenter style={{ borderRight: 'none' }}>CyberColleague</NavbarCenter>
      </Navbar>

      <main className="flex flex-1 flex-col gap-5 overflow-auto px-6 py-5">
        <section className="flex max-w-3xl flex-col gap-3">
          <div className="text-sm text-foreground-secondary">Bridge: {pingStatus}</div>
          <div className="flex gap-2">
            <Input
              value={goal}
              onChange={(event) => setGoal(event.target.value)}
              placeholder="Goal"
              onKeyDown={(event) => {
                if (event.key === 'Enter' && !isStarting) {
                  void handleStartTask()
                }
              }}
            />
            <Button onClick={handleStartTask} loading={isStarting}>
              开始任务
            </Button>
          </div>
          {error && <div className="text-sm text-error-text">{error}</div>}
        </section>

        {checklist && (
          <section className="flex max-w-3xl flex-col gap-3">
            <div className="text-base font-medium">{checklist.goal || goal}</div>
            <div className="flex flex-col overflow-hidden rounded-lg border border-border">
              {checklist.slots.map((slot) => (
                <div key={slot.key} className="flex gap-3 border-b border-border px-4 py-3 last:border-b-0">
                  <span className="w-5 shrink-0 text-center">{slot.status === 'filled' ? '✓' : '✗'}</span>
                  <div className="min-w-0 flex-1">
                    <div className="text-sm text-foreground">{slot.description}</div>
                    {slot.status === 'filled' && slot.value !== undefined && (
                      <div className="mt-1 break-words text-xs text-foreground-secondary">{String(slot.value)}</div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </section>
        )}
      </main>
    </div>
  )
}

export default CyberColleaguePage
