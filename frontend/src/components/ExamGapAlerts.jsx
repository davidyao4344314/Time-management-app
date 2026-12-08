import { useEffect, useState } from 'react'

export default function ExamGapAlerts({ onStudyDraft }) {
  const [gaps, setGaps] = useState(null)
  const [error, setError] = useState(false)
  const [dismissed, setDismissed] = useState(() => {
    try { return JSON.parse(sessionStorage.getItem('dismissed-exam-gaps')) || [] } catch { return [] }
  })

  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/study-planning/exam-gaps', { cache: 'no-store', signal: controller.signal })
      .then(response => {
        if (!response.ok) throw new Error()
        return response.json()
      })
      .then(data => { if (!controller.signal.aborted) setGaps(data) })
      .catch(() => { if (!controller.signal.aborted) setError(true) })
    return () => controller.abort()
  }, [])

  function dismiss(key) {
    const next = [...dismissed, key]
    setDismissed(next)
    try { sessionStorage.setItem('dismissed-exam-gaps', JSON.stringify(next)) } catch { /* This visit still works. */ }
  }

  const visible = gaps?.filter(exam => !dismissed.includes(`${exam.id}:${exam.date}`))
  return <section className="home-section" aria-labelledby="exam-gap-heading">
    <h3 id="exam-gap-heading">Needs Attention</h3>
    {error ? <p role="alert">Could not check upcoming exams.</p> : !visible ? <p>Checking upcoming exams…</p>
      : visible.length === 0 ? <p>No exam prep gaps to show.</p> : <ul className="session-list">
        {visible.map(exam => {
          const key = `${exam.id}:${exam.date}`
          return <li className="session-card" key={key}>
            <p><strong>{exam.name}</strong> · {exam.date}. No timed study session for {exam.subject} is scheduled before this exam.</p>
            <div className="session-toolbar">
              <button type="button" onClick={() => onStudyDraft(
                `Check my calendar and propose study sessions for ${exam.subject} before my exam on ${exam.date}. Keep changes pending my approval.`
              )}>Draft a study plan</button>
              <button type="button" onClick={() => dismiss(key)}>Dismiss</button>
            </div>
          </li>
        })}
      </ul>}
  </section>
}
