import { Link } from 'react-router-dom'

function Stats() {
  return (
    <div className="page-bg stats-page">
      <section className="app-card stats-card">
      <div className="card-sparkle" aria-hidden="true">⭐ 📈 ⭐</div>
      <h1>Your Learning Journey</h1>
      <p>Your progress charts are coming soon. Keep exploring!</p>
      <Link className="button-link" to="/dashboard">Back to Dashboard</Link>
      </section>
    </div>
  )
}

export default Stats
