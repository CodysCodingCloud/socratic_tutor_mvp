import { Link, useNavigate, useLocation } from 'react-router-dom'
import { useState } from 'react'
import './Login.css'
import { loginUser } from '../services/authService'

function Login() {
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const navigate = useNavigate()
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function handleSubmit(e) {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
    const data = await loginUser(email, password);

    sessionStorage.setItem('token', data.token);
    sessionStorage.setItem('user', JSON.stringify(data.user));

    const destination = location.state?.from

    navigate(
      destination
        ? `${destination.pathname}${destination.search || ''}`
        : '/dashboard',
      { replace: true }
    )

    } catch (error) {
      setError(error.message);
    } finally {
      setLoading(false);
    }
  }



  return (
    <div className="login-page page-bg">
      <div className="login-card app-card">
        <div className="card-sparkle" aria-hidden="true">✦ ✏️ ✦</div>
        <h1>Welcome back!</h1>
        <p className="form-intro">Ready for another math adventure?</p>
        <form className="auth-form" onSubmit={handleSubmit}>
          <div>
            <input
              type="email"
              aria-label="Email address"
              placeholder="Email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </div>
          <div>
            <input
              type={showPassword ? 'text' : 'password'}
              aria-label="Password"
              placeholder="Password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
            <button type="button" onClick={() => setShowPassword(!showPassword)}>
              {showPassword ? 'Hide' : 'Show'}
            </button>
          </div>
          <div>
            {error && <p className="error">{error}</p>}
            <button type="submit" disabled={loading}>
              {loading ? 'Logging in...' : 'Log In'}
            </button>
          </div>
        </form>
        <p className="auth-footer">New here? <Link to="/signup">Create an account</Link></p>
        <Link className="back-link" to="/">← Back to home</Link>
      </div>
    </div>
  )
}

export default Login
