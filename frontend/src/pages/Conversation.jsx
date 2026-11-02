
import { Link } from 'react-router-dom'
import { useState, useEffect, useRef } from 'react'
import './Conversation.css'
import { sendMessage } from '../services/chatService'
import { getCurriculum } from '../services/curriculumService'

function Conversation() {
  // Chat state
  const [messages, setMessages] = useState([
    {
      id: 1,
      sender: 'tutor',
      text: 'Hi! What would you like to practice today?',
    },
    {
      id: 2,
      sender: 'student',
      text: 'I want to practice fractions.',
    },
  ])

  const [input, setInput] = useState('')
  const [error, setError] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const bottomRef = useRef(null)

  // Problem selection state
  const [selectedGrade, setSelectedGrade] = useState('')
  const [selectedDomain, setSelectedDomain] = useState('')
  const [selectedProblem, setSelectedProblem] = useState(null)

  // Curriculum state
  const [curriculum, setCurriculum] = useState([])
  const [curriculumLoading, setCurriculumLoading] = useState(true)

  // Load curriculum from FastAPI when the page opens
  useEffect(() => {
    async function loadCurriculum() {
      try {
        const data = await getCurriculum()

        console.log('Curriculum from backend:', data)

        setCurriculum(data)
      } catch (err) {
        console.error('Curriculum loading error:', err)
        setError(err.message)
      } finally {
        setCurriculumLoading(false)
      }
    }

    loadCurriculum()
  }, [])

  // Find the curriculum object matching the selected grade
  const gradeData = curriculum.find(
    (item) => String(item.gradeLevel) === selectedGrade
  )

  // Get domains for the selected grade
  const availableDomains = gradeData?.domains ?? []

  // Scroll to the latest message
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, selectedProblem])

  // Send student messages
  async function handleSubmit(e) {
    e.preventDefault()

    const text = input.trim()

    if (text === '') {
      setError('Please type a message before sending.')
      return
    }

    setMessages((prev) => [
      ...prev,
      {
        id: Date.now(),
        sender: 'student',
        text,
      },
    ])

    setInput('')
    setError('')
    setIsLoading(true)

    try {
      const reply = await sendMessage(text)

      setMessages((prev) => [...prev, reply])
    } catch (err) {
      console.error('Message error:', err)
      setError("The tutor couldn't respond. Please try again.")
    } finally {
      setIsLoading(false)
    }
  }

  // Find a problem (API integration comes next)
  function handleFindProblem(e) {
    e.preventDefault()

    if (!selectedGrade || !selectedDomain) {
      setError('Please select a grade and domain.')
      return
    }

    setError('Problem selection API is not connected yet.')
  }

  return (
    <div className="conversation-page">

      <div className="conversation-header">
        <h1>Conversation</h1>
        <Link to="/dashboard">Back to Dashboard</Link>
      </div>

      {!selectedProblem ? (
        <div className="problem-selection">

          <h2>Choose a math problem</h2>
          <p>Select a grade and math topic to get started.</p>

          {curriculumLoading ? (
            <p>Loading curriculum...</p>
          ) : (
            <form onSubmit={handleFindProblem}>

              {/* Grade selection */}
              <label htmlFor="grade">Grade</label>

              <select
                id="grade"
                value={selectedGrade}
                onChange={(e) => {
                  setSelectedGrade(e.target.value)
                  setSelectedDomain('')
                  setError('')
                }}
              >
                <option value="">Select a grade</option>

                {curriculum.map((item) => (
                  <option
                    key={item.gradeLevel}
                    value={String(item.gradeLevel)}
                  >
                    Grade {item.gradeLevel}
                  </option>
                ))}
              </select>

              {/* Domain selection */}
              <label htmlFor="domain">Math domain</label>

              <select
                id="domain"
                value={selectedDomain}
                disabled={!selectedGrade}
                onChange={(e) => {
                  setSelectedDomain(e.target.value)
                  setError('')
                }}
              >
                <option value="">Select a domain</option>

                {availableDomains.map((domain) => (
                  <option
                    key={domain.domainId}
                    value={domain.domainId}
                  >
                    {domain.domainName}
                  </option>
                ))}
              </select>

              <button
                type="submit"
                disabled={!selectedGrade || !selectedDomain}
              >
                Find a Problem
              </button>

            </form>
          )}

          {error && (
            <p className="status error">{error}</p>
          )}

        </div>
      ) : (
        <>
          {/* Conversation messages */}
          <div className="chat">
            {messages.map((message) => (
              <div
                key={message.id}
                className={`message ${message.sender}`}
              >
                {message.text}
              </div>
            ))}

            <div ref={bottomRef} />
          </div>

          {isLoading && (
            <p className="status">Tutor is typing...</p>
          )}

          {error && (
            <p className="status error">{error}</p>
          )}

          {/* Message input */}
          <form
            className="chat-input"
            onSubmit={handleSubmit}
          >
            <input
              type="text"
              placeholder="Type your message..."
              value={input}
              onChange={(e) => {
                setInput(e.target.value)
                setError('')
              }}
            />

            <button
              type="submit"
              disabled={isLoading}
            >
              Send
            </button>
          </form>
        </>
      )}
    </div>
  )
}

export default Conversation
