import { Link } from 'react-router-dom'
import { useEffect, useState } from 'react'
import SideMenu from '../components/SideMenu'
import { listConversations } from '../services/conversationService'
import { getStats } from '../services/statsService'
import './Dashboard.css'

// Describe one conversation in the list: its end state, or its turn count.
function describeConversation(item) {
  if (item.closedReason === 'completed') return 'Completed'
  if (item.closedReason === 'turn_limit_reached') return 'Turn limit reached'

  if (!Number.isInteger(item.chatAttemptNum)) return ''

  return `${item.chatAttemptNum} turn${item.chatAttemptNum === 1 ? '' : 's'}`
}

function Dashboard() {
  const [menuOpen, setMenuOpen] = useState(false)
  // null while the list loads.
  const [conversations, setConversations] = useState(null)
  const [conversationsError, setConversationsError] = useState('')

  const [performance, setPerformance] = useState(null)

  useEffect(() => {
    let cancelled = false
    getStats().then(data => {
      if (!cancelled) setPerformance(data.performance ?? null)
    }).catch(() => {})
    return () => { cancelled = true }
  }, [])

  // Load the earlier conversations of the user.
  useEffect(() => {
    let cancelled = false

    listConversations()
      .then((data) => {
        if (!cancelled) setConversations(data.conversations ?? [])
      })
      .catch((err) => {
        if (cancelled) return
        setConversations([])
        setConversationsError(err.message || 'Could not load your conversations.')
      })

    return () => {
      cancelled = true
    }
  }, [])

  return (
    <div className="page-bg dashboard-page">
      <div className="dashboard-hamburger">
        <button type="button" onClick={() => setMenuOpen(true)}>
          ☰ Menu
        </button>
      </div>

      <SideMenu isOpen={menuOpen} onClose={() => setMenuOpen(false)} />
    <div className="dashboard-card app-card">
      <div className="card-sparkle" aria-hidden="true">✦ ⭐ ✦</div>
        <h1>Your Learning Club</h1>
      <p>Welcome back, explorer! Ready for a new challenge?</p>

      <Link className="button-link dashboard-start" to="/conversation">✏️ Start practicing</Link>
      <div className="progress-preview">
        <h2>⭐ Look how far you've come!</h2>

        {performance ? (
          <div className="dashboard-progress-grid">
            <div>
              <strong>{performance.problemsTried}</strong>
              <span>Practiced</span>
            </div>

            <div>
              <strong>{performance.solvedCorrectly}</strong>
              <span>Solved</span>
            </div>

            <div>
              <strong>
                {performance.problemsTried > 0
                  ? `${Math.round(
                      (performance.solvedCorrectly /
                        performance.problemsTried) * 100
                    )}%`
                  : '—'}
              </strong>
              <span>Success rate</span>
            </div>
          </div>
        ) : (
          <p>Your learning journey awaits!</p>
        )}

        <Link className="button-link" to="/stats">
          Explore my progress →
        </Link>
      </div>

      <section className="conversation-list" aria-labelledby="conversation-list-heading">
        <h2 id="conversation-list-heading">Your conversations</h2>

        {conversations === null ? (
          <p role="status">Loading your conversations...</p>
        ) : conversations.length === 0 ? (
          <p>Start a problem, and it appears here.</p>
        ) : (
          <ul>
            {conversations.map((item) => (
              <li key={item.conversationId}>
                <Link to={`/conversation/${item.conversationId}`}>
                  <span className="conversation-list-statement">
                    {item.statement}
                  </span>
                  <span className="conversation-list-meta">
                    Grade {item.grade} · {describeConversation(item)}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}

        {conversationsError && (
          <p className="conversation-list-error" role="alert">
            {conversationsError}
          </p>
        )}
      </section>
    </div>
    </div>
  )
}

export default Dashboard
