import { useState } from 'react'
import SideMenu from '../components/SideMenu'
import './Dashboard.css'

function Dashboard() {
  const [menuOpen, setMenuOpen] = useState(false)

  return (
    <div className="page-bg">
      <div className="dashboard-header">
        <button type="button" onClick={() => setMenuOpen(true)}>
          ☰ Menu
        </button>
      </div>

      <SideMenu isOpen={menuOpen} onClose={() => setMenuOpen(false)} />

      <h1>Dashboard</h1>
      <p>Welcome back! Ready to keep learning?</p>

      <div>
        <h2>Your progress</h2>
        <p>Sessions completed: 0</p>
        <p>Current streak: 0 days</p>
      </div>
    </div>
  )
}

export default Dashboard
