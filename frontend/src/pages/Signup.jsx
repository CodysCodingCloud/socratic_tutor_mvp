import { Link, useNavigate } from 'react-router-dom'
import { useState } from 'react'
import { registerUser } from '../services/authService'
import './Signup.css'

function Signup() {
  const [firstName, setFirstName] = useState('')
  const [lastName, setLastName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [showConfirm, setShowConfirm] = useState(false)
  const [error, setError] = useState('')
  const [grade, setGrade] = useState('')
  const navigate = useNavigate()

  async function handleSubmit(e) {
    e.preventDefault()
    if (password !== confirmPassword) {
      setError('Passwords do not match. Please check them and try again.')
      return
    }
    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    setError('')

    const userData = {
      first_name: firstName,
      last_name: lastName,
      email,
      password,
      grade_level: Number(grade)
    }

    try {
      const data = await registerUser(userData);

      sessionStorage.setItem('token', data.token);
      sessionStorage.setItem('user', JSON.stringify(data.user));

      navigate('/dashboard');

    } catch (error) {
      setError(error.message);
    }


  }

  return (
    <div className="page-bg signup-page">
      <div className="signup-card app-card">
        <div className="card-sparkle" aria-hidden="true">⭐ 📚 ⭐</div>
        <h1>Join the adventure!</h1>
        <p className="form-intro">Let’s make learning math fun.</p>
        <form className="auth-form" onSubmit={handleSubmit}>
          <div>
            <input type="text" placeholder="First Name" value={firstName}
              onChange={(e) => setFirstName(e.target.value)} required />
            <input type="text" placeholder="Last Name" value={lastName}
              onChange={(e) => setLastName(e.target.value)} required />
          </div>
          <div>
            <input type="email" placeholder="Email Address" value={email}
              onChange={(e) => setEmail(e.target.value)} required />
          </div>
          <div>
            <select value={grade}
              onChange={(e) => setGrade(e.target.value)} required>
              <option value="" disabled>Select a grade</option>
              <option value={0}>Kindergarten</option>
              {Array.from({ length: 12 }, (_, i) => i + 1).map((g) => (
                <option key={g} value={g}>Grade {g}</option>
              ))}
            </select>
          </div>
          <div>
            <input
              type={showPassword ? 'text' : 'password'}
              placeholder="Password"
              value={password}
              onChange={(e) => {
                setPassword(e.target.value)
                setError('')
              }}
              required
            />
            <button type="button" onClick={() => setShowPassword(!showPassword)}>
              {showPassword ? 'Hide' : 'Show'}
            </button>
          </div>
          <div>
            <input
              type={showConfirm ? 'text' : 'password'}
              placeholder="Confirm your Password"
              value={confirmPassword}
              onChange={(e) => {
                setConfirmPassword(e.target.value)
                setError('')
              }}
              required
            />
            <button type="button" onClick={() => setShowConfirm(!showConfirm)}>
              {showConfirm ? 'Hide' : 'Show'}
            </button>
          </div>

          {error && <p>{error}</p>}

          <button type="submit">Sign Up</button>
        </form>
        <p className="auth-footer">Already have an account? <Link to="/login">Log in</Link></p>
        <Link className="back-link" to="/">← Back to home</Link>
    </div></div>
  )
}

export default Signup
