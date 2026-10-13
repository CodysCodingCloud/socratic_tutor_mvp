import { Link } from 'react-router-dom'

function Welcome() {
  return (
    <div className="page-bg">
      <h1>Welcome to Tutor App</h1>
      <p>Learn smarter, one conversation at a time.</p>
      <Link to="/login"><button>Log in</button></Link>
      <Link to="/signup"><button>Sign up</button></Link>
    </div>
  )
}

export default Welcome
