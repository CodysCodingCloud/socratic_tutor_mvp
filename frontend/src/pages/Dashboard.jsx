import { Link } from 'react-router-dom'
import { useState } from 'react'
import SideMenu from '../components/SideMenu'
import './Dashboard.css'

function Dashboard() {
  const [menuOpen, setMenuOpen] = useState(false)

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
        <h2>⭐ Your progress</h2>
        <p>Progress tracking is coming soon!</p>
      </div>
    </div>
    </div>
  )
}

export default Dashboard
