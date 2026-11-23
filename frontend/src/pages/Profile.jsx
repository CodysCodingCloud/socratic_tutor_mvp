import { Link } from 'react-router-dom'
import './Profile.css'





function Profile() {
  const user = JSON.parse(
  sessionStorage.getItem('user') || 'null'
  )
  const grade =
    user?.grade_level == null
      ? ''
      : String(user.grade_level) === '0'
        ? 'K'
        : user.grade_level

  return (
    <div className="page-bg profile-page">
    <div className="profile-layout app-card">
      <div className="profile-main">
        <div className="card-sparkle" aria-hidden="true">⭐ ✦ ⭐</div>
          <h1>My Explorer Profile</h1>
          <p>Every learner has their own superpowers!</p>
          <Link className="button-link" to="/conversation">✏️ Practice math</Link>
      </div>

      <div className="profile-info">
        <h2>📚 My Details</h2>
        <p><strong>First name:</strong> {user?.first_name}</p>
        <p><strong>Last name:</strong> {user?.last_name}</p>
        <p><strong>Email:</strong> {user?.email}</p>
        <p><strong>Grade:</strong> {grade}</p>
      </div>
        <Link className="back-link" to="/dashboard">← Back to Dashboard</Link>
      </div>
    </div>
  )
}

export default Profile
