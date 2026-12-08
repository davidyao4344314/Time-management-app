import { useEffect, useRef, useState } from 'react'

const endpoint = '/api/study-planning/goals'

async function readGoals(signal) {
  const response = await fetch(endpoint, { signal, cache: 'no-store' })
  if (!response.ok) throw new Error('Could not load weekly goals.')
  return response.json()
}

export default function WeeklyStudyGoals({ onStudyDraft, sessionRevision }) {
  const [data, setData] = useState(null)
  const [subject, setSubject] = useState('')
  const [minutes, setMinutes] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [revision, setRevision] = useState(0)
  const mutation = useRef(null)

  useEffect(() => {
    const controller = new AbortController()
    readGoals(controller.signal)
      .then(result => { if (!controller.signal.aborted) { setData(result); setError('') } })
      .catch(failure => { if (!controller.signal.aborted) setError(failure.message) })
    return () => controller.abort()
  }, [revision, sessionRevision])

  useEffect(() => () => mutation.current?.abort(), [])

  async function changeGoal(method, body) {
    if (mutation.current) return
    const controller = new AbortController()
    mutation.current = controller
    setBusy(true)
    setError('')
    try {
      const response = await fetch(endpoint, {
        method, signal: controller.signal, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      })
      if (!response.ok) {
        const result = await response.json()
        throw new Error(typeof result.detail === 'string' ? result.detail : 'Could not save the goal.')
      }
      if (!controller.signal.aborted) {
        setSubject('')
        setMinutes('')
        setRevision(value => value + 1)
      }
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure.message)
    } finally {
      mutation.current = null
      if (!controller.signal.aborted) setBusy(false)
    }
  }

  return <section className="session-log" aria-labelledby="weekly-goals-heading">
    <h3 id="weekly-goals-heading">Weekly study goals</h3>
    <p>Set a recurring target for a subject. Progress resets each Monday and uses activities in the Study category.</p>
    <form className="session-toolbar" onSubmit={event => {
      event.preventDefault()
      changeGoal('PUT', { subject: subject.trim(), target_minutes: Number(minutes) })
    }}>
      <label>Subject <input value={subject} maxLength={100} required disabled={busy}
        onChange={event => setSubject(event.target.value)} /></label>
      <label>Minutes per week <input type="number" min={1} max={10080} step={1} required value={minutes} disabled={busy}
        onChange={event => setMinutes(event.target.value)} /></label>
      <button type="submit" disabled={busy || !subject.trim()}>Save goal</button>
    </form>
    {error && <p role="alert">{error} <button type="button" onClick={() => setRevision(value => value + 1)}>Reload goals</button></p>}
    {data && <>
      <p>{data.start} – {data.end}</p>
      {!data.goals.length && <p>No weekly goals yet.</p>}
      <ul className="session-list">{data.goals.map(goal => <li className="session-card" key={goal.subject}>
        <strong>{goal.subject}</strong> · {goal.target_minutes} min target
        <p>{goal.logged_minutes} min logged · {goal.planned_minutes} min upcoming · {goal.unplanned_minutes} min left to plan</p>
        <div className="session-toolbar">
          {goal.unplanned_minutes > 0 && <button type="button" onClick={() => onStudyDraft(
            `Check my calendar and propose ${goal.unplanned_minutes} more minutes of study for ${goal.subject} this week, by ${data.end}, to meet my weekly goal. Keep proposals pending my approval.`
          )}>Draft remaining study time</button>}
          <button type="button" disabled={busy} onClick={() => { setSubject(goal.subject); setMinutes(String(goal.target_minutes)) }}>Edit goal</button>
          <button type="button" disabled={busy} onClick={() => changeGoal('DELETE', { subject: goal.subject })}>Remove goal</button>
        </div>
      </li>)}</ul>
    </>}
  </section>
}
