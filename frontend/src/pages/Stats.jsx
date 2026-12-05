import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { getStats } from '../services/statsService'
import { listConversations } from '../services/conversationService'
import './Stats.css'

const TOPICS = {
  CC: 'Counting and cardinality', OA: 'Operations and algebraic thinking',
  NBT: 'Number and operations in base ten', NF: 'Number and operations — fractions',
  MD: 'Measurement and data', G: 'Geometry', RP: 'Ratios and proportional relationships',
  NS: 'The number system', EE: 'Expressions and equations',
  SP: 'Statistics and probability', F: 'Functions',
}

function summarize(conversations) {
  const topics = new Map()
  const days = new Set()
  let turns = 0
  let turnRecords = 0
  for (const item of conversations) {
    const code = String(item.standardCode ?? '').toUpperCase().match(/^(?:\d+|K)\.([A-Z]+)(?:\.|$)/)?.[1]
    const topic = TOPICS[code] ?? 'Other topics'
    topics.set(topic, (topics.get(topic) ?? 0) + 1)
    if (Number.isFinite(item.chatAttemptNum)) {
      turns += item.chatAttemptNum
      turnRecords += 1
    }
    if (item.updatedAt) {
      // MongoDB stores UTC; FastAPI may serialize timestamps without an offset.
      const raw = String(item.updatedAt)
      const date = new Date(/(?:Z|[+-]\d{2}:?\d{2})$/i.test(raw) ? raw : `${raw}Z`)
      if (!Number.isNaN(date.getTime())) days.add(date.toDateString())
    }
  }
  return {
    topics: [...topics.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])),
    average: turnRecords ? (turns / turnRecords).toFixed(1) : '—',
    days,
  }
}

function PracticeCalendar({ days }) {
  const [month, setMonth] = useState(() => {
    const now = new Date()
    return new Date(now.getFullYear(), now.getMonth(), 1)
  })
  const year = month.getFullYear()
  const monthIndex = month.getMonth()
  const offset = (month.getDay() + 6) % 7
  const count = new Date(year, monthIndex + 1, 0).getDate()
  const dates = Array.from({ length: count }, (_, i) => new Date(year, monthIndex, i + 1))
  const activeCount = dates.filter(date => days.has(date.toDateString())).length
  const now = new Date()
  const currentMonth = year === now.getFullYear() && monthIndex === now.getMonth()
  const move = delta => setMonth(previous => new Date(previous.getFullYear(), previous.getMonth() + delta, 1))

  return (
    <section className="stats-panel stats-calendar" aria-labelledby="calendar-heading">
      <h2 id="calendar-heading">Your practice calendar</h2>
      <p className="stats-note">Small steps add up!</p>
      <div className="stats-calendar-nav">
        <button type="button" aria-label="Previous month" onClick={() => move(-1)}>‹</button>
        <strong aria-live="polite">{month.toLocaleDateString('en-US', { month: 'long', year: 'numeric' })}</strong>
        <button type="button" aria-label="Next month" disabled={currentMonth} onClick={() => move(1)}>›</button>
      </div>
      <div className="stats-calendar-grid">
        {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map(day => (
          <span className="stats-weekday" key={day}>{day}</span>
        ))}
        {Array.from({ length: offset }, (_, i) => <span key={`blank-${i}`} aria-hidden="true" />)}
        {dates.map(date => {
          const active = days.has(date.toDateString())
          return <span key={date.getDate()} className={`stats-day${active ? ' practiced' : ''}`} aria-label={`${date.toLocaleDateString()}${active ? ': practice recorded' : ': no recent activity recorded'}`} title={active ? 'Practice recorded' : 'No recent activity recorded'}>{date.getDate()}</span>
        })}
      </div>
      <p className="stats-calendar-legend"><span aria-hidden="true" /> Math practice day</p>
      <p className="stats-calendar-count"><strong>{activeCount}</strong> {activeCount === 1 ? 'day' : 'days'} of practice shown this month</p>
      <p className="stats-note">Highlighted days show the last day you worked on each recent problem. Earlier activity may not appear.</p>
    </section>
  )
}

function Stats() {
  const [performance, setPerformance] = useState(null)
  const [conversations, setConversations] = useState(null)
  const [statsError, setStatsError] = useState('')
  const [practiceError, setPracticeError] = useState('')

  useEffect(() => {
    let cancelled = false
    getStats().then(data => {
      if (!data.performance || !Number.isFinite(data.performance.problemsTried) ||
          !Number.isFinite(data.performance.solvedCorrectly)) throw new Error('Progress data is unavailable.')
      if (!cancelled) setPerformance(data.performance)
    }).catch(err => { if (!cancelled) setStatsError(err.message || 'Could not load progress.') })
    listConversations().then(data => {
      if (!Array.isArray(data.conversations)) throw new Error('Practice history is unavailable.')
      if (!cancelled) setConversations(data.conversations)
    }).catch(err => { if (!cancelled) setPracticeError(err.message || 'Could not load practice history.') })
    return () => { cancelled = true }
  }, [])

  const tried = performance?.problemsTried ?? 0
  const solved = performance?.solvedCorrectly ?? 0
  const rate = tried > 0 ? `${Math.round(solved / tried * 100)}%` : '—'
  const recent = conversations === null ? null : summarize(conversations)

  return (
    <div className="page-bg stats-page">
      <section className="app-card stats-card">
        <h1>Your Learning Journey</h1>
        <p className="stats-subtitle">Every problem helps you grow!</p>
        <h2>Look how far you’ve come!</h2>
        {statsError ? <p className="stats-status error" role="alert">{statsError}</p> : !performance ? (
          <p role="status">Getting your progress ready…</p>
        ) : (
          <>
            <dl className="stats-grid">
              <div><dt>Problems practiced</dt><dd>{tried}</dd></div>
              <div><dt>Solved correctly</dt><dd>{solved}</dd></div>
              <div><dt>Success rate</dt><dd>{rate}</dd></div>
            </dl>
            {!tried && <p className="stats-note">Try your first problem to unlock your success rate!</p>}
          </>
        )}
        <section className="stats-section" aria-labelledby="practice-heading">
          <h2 id="practice-heading">Your recent practice</h2>
          <p className="stats-note">A peek at your last 20 practice sessions (or fewer).</p>
          {practiceError ? <p className="stats-status error" role="alert">{practiceError}</p> : !recent ? (
            <p role="status">Finding your recent math adventures…</p>
          ) : (
            <>
              <div className="stats-practice-layout">
                <section className="stats-panel" aria-labelledby="topics-heading">
                  <h2 id="topics-heading">What you've been practicing</h2>
              {conversations.length === 0 ? <p>Your math adventure starts here. Pick a problem to get going!</p> : (
                <ul className="stats-topics">
                  {recent.topics.map(([topic, count]) => (
                    <li key={topic}>
                      <div className="stats-topic-label"><span>{topic}</span><strong>{count}</strong></div>
                      <div className="stats-track" aria-hidden="true"><div className="stats-fill" style={{ width: `${count / conversations.length * 100}%` }} /></div>
                    </li>
                  ))}
                </ul>
              )}
                </section>
                <PracticeCalendar days={recent.days} />
              </div>
              <dl className="stats-grid stats-engagement">
                <div><dt>Average turns per problem</dt><dd>{recent.average}</dd><p className="stats-note">Every question, idea, and try is part of learning.</p></div>
              </dl>
            </>
          )}
        </section>
        <Link className="button-link" to="/dashboard">Back to my dashboard</Link>
      </section>
    </div>
  )
}

export default Stats
