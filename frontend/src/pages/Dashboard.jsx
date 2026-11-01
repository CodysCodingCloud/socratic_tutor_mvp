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
    <div className="dashboard-card">
      <h1>Dashboard</h1>
      <p>Welcome back! Ready to keep learning?</p>

      <div>
        <h2>Your progress</h2>
        <p>Problems solved: 12</p>
        <p>Current streak: 5 days</p>
      </div>
    </div>
    </div>
  )
}

export default Dashboard
