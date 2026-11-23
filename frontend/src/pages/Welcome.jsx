import { Link } from 'react-router-dom'
import './Welcome.css'

function Welcome() {
  return (
    <div className="page-bg welcome-page">
    <div className="welcome-card app-card">
      <div className="card-sparkle" aria-hidden="true">⭐ ✨ 📐</div>
      <h1>Welcome to you Socratic Tutor</h1>
      <p>Explore problems, ask questions, and understand new topics one step at a time!</p>
      <div className="welcome-actions">
        <Link className="button-link" to="/signup">I am new here!</Link>
        <Link className="button-link button-link-outline" to="/login">I already have an account</Link>
      </div>
    </div>
    </div>
  )
}

export default Welcome
