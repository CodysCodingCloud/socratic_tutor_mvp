import { Link } from 'react-router-dom'
import {  useState, useEffect, useRef  } from 'react'
import './Conversation.css'
import { sendMessage } from '../services/chatService'

function Conversation() {
  const [messages, setMessages] = useState([
    { id: 1, sender: 'tutor', text: 'Hi! What would you like to practice today?' },
    { id: 2, sender: 'student', text: 'I want to practice fractions.' },
  ])
  const [input, setInput] = useState('')
  const [error, setError] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const bottomRef = useRef(null)

  async function handleSubmit(e) {
    e.preventDefault()
    const text = input.trim()
    if (text === '') {
      setError('Please type a message before sending.')
      return
    }
    setMessages((prev) => [...prev, { id: Date.now(), sender: 'student', text }])
    setInput('')
    setError('')

    setIsLoading(true)
    try {
      const reply = await sendMessage(text)
      setMessages((prev) => [...prev, reply])
    } catch (err) {
      console.log(err)
      setError("The tutor couldn't respond. Please try again.")
    } finally {
      setIsLoading(false)
    }
  }

  useEffect(() => {
    bottomRef.current.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  return (
    <div className="conversation-page">
      <div className="conversation-header">
        <h1>Conversation</h1>
        <Link to="/dashboard">Back to Dashboard</Link>
      </div>

      <div className="chat">
        {messages.map((message) => (
          <div key={message.id} className={`message ${message.sender}`}>
            {message.text}
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      {isLoading && <p className="status">Tutor is typing...</p>}
      {error && <p className="status error">{error}</p>}

      <form className="chat-input" onSubmit={handleSubmit}>
        <input
          type="text"
          placeholder="Type your message..."
          value={input}
          onChange={(e) => {
            setInput(e.target.value)
            setError('')
          }}
        />
        <button type="submit" disabled={isLoading}>Send</button>
      </form>
    </div>
  )
}

export default Conversation
