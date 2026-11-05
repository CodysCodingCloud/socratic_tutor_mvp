import { Link } from 'react-router-dom'
import './Profile.css'





function Profile() {
  const user = JSON.parse(
  sessionStorage.getItem('user') || 'null'
  )

  return (
    <div className="page-bg">
    <div className="profile-layout">
      <div className="profile-main">
        {/* Your existing Profile page content */}
      </div>

      <div className="profile-info">
        <h2>Personal Information</h2>
        <p><strong>First name:</strong> {user?.first_name}</p>
        <p><strong>Last name:</strong> {user?.last_name}</p>
        <p><strong>Email:</strong> {user?.email}</p>
        <p><strong>Grade:</strong> {user?.grade_level}</p>
      </div>
        <Link to="/dashboard">Back to Dashboard</Link>
      </div>
    </div>
  )
}

export default Profile
