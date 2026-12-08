import { useEffect, useState } from 'react'

export default function StudyRecovery({ session, date, onStudyDraft }) {
  const [requested, setRequested] = useState(false)
  const [result, setResult] = useState(null)
  useEffect(() => {
    if (!requested) return
    const controller = new AbortController()
    fetch(`/api/study-planning/recovery/${session.activity_id}/${date}`, { signal: controller.signal, cache: 'no-store' })
      .then(async response => {
        const data = await response.json()
        if (!response.ok) throw new Error(data.detail || 'Could not check the calendar.')
        if (!controller.signal.aborted) setResult({ slots: data })
      })
      .catch(error => {
        if (!controller.signal.aborted) setResult({ error: error.message })
      })
    return () => controller.abort()
  }, [requested, session.activity_id, date])

  return <div>
    <button type="button" disabled={requested && !result} onClick={() => {
      if (requested) { setRequested(false); setResult(null) }
      else setRequested(true)
    }}>{requested ? 'Hide recovery options' : 'Find replacement times'}</button>
    {requested && !result && <p role="status">Checking the calendar…</p>}
    {result?.error && <p role="alert">{result.error}</p>}
    {result?.slots?.length === 0 && <p>No suitable slots found in the next seven days before the next exam, if scheduled.</p>}
    {result?.slots?.map(slot => <p key={`${slot.date}-${slot.start}`}>
      {slot.date} · {slot.start}–{slot.end}{' '}
      <button type="button" onClick={() => onStudyDraft(
        `Check my calendar and propose a new make-up study session for ${session.subject || session.name} on ${slot.date}, ${slot.start}–${slot.end}. Keep my original missed session and its log. If this time is no longer free, tell me before proposing a different time.`
      )}>Draft this session</button>
    </p>)}
  </div>
}
