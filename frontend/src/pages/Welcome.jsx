import { Link } from 'react-router-dom'
import './Welcome.css'

function Welcome() {
  return (
    <div className="page-bg welcome-page">
    <div className="welcome-card">
      <h1>Welcome to Tutor App</h1>
      <p>Learn smarter, one conversation at a time.</p>
      <Link to="/login"><button>Log in</button></Link>
      <Link to="/signup"><button>Sign up</button></Link>
    </div>
    </div>
  )
}

export default Welcome
