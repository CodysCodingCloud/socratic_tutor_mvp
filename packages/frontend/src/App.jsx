import { Routes, Route } from 'react-router-dom'
import Welcome from './pages/Welcome'
import Login from './pages/Login'
import Signup from './pages/Signup'
import Dashboard from './pages/Dashboard'
import Conversation from './pages/Conversation'
import Options from './pages/Options'
import Stats from './pages/Stats'

function App() {
  return (
    <Routes>
      <Route path="/" element={<Welcome />} />
      <Route path="/login" element={<Login />} />
      <Route path="/signup" element={<Signup />} />
      <Route path="/dashboard" element={<Dashboard />} />
      <Route path="/conversation" element={<Conversation />} />
      <Route path="/options" element={<Options />} />
      <Route path="/stats" element={<Stats />} />
    </Routes>
  )
}

export default App
