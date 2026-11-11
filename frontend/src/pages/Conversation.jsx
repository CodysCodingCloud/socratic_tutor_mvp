
import { Link } from 'react-router-dom'
import { useState, useEffect, useRef } from 'react'
import './Conversation.css'

import {
  getCurriculum,
  getProblem
} from '../services/curriculumService'

import {
  createConversation,
  sendMessage
} from '../services/conversationService'

function Conversation() {
  // --------------------
  // Chat state
  // --------------------
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [error, setError] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const bottomRef = useRef(null)

  // --------------------
  // Problem selection
  // --------------------

  // Default to the student's registered grade,
  // but allow them to select another grade.
  const [selectedGrade, setSelectedGrade] = useState(() => {
    try {
      const user = JSON.parse(
        sessionStorage.getItem('user') || 'null'
      )

      return user?.grade_level != null
        ? String(user.grade_level) === '0'
          ? 'K'
          : String(user.grade_level)
        : ''
    } catch {
      return ''
    }
  })

  const [selectedDomain, setSelectedDomain] = useState('')
  const [selectedProblem, setSelectedProblem] = useState(null)
  const [conversationId, setConversationId] = useState(null)

  // --------------------
  // Curriculum
  // --------------------
  const [curriculum, setCurriculum] = useState([])
  const [curriculumLoading, setCurriculumLoading] = useState(true)

  // Load curriculum when the component mounts
  useEffect(() => {
    async function loadCurriculum() {
      try {
        const data = await getCurriculum()
        setCurriculum(data)
      } catch (err) {
        console.error('Curriculum loading error:', err)
        setError(err.message || 'Could not load curriculum.')
      } finally {
        setCurriculumLoading(false)
      }
    }

    loadCurriculum()
  }, [])

  // Find curriculum matching the selected grade
  const gradeData = curriculum.find(
    (item) => String(item.gradeLevel) === selectedGrade
  )

  // Get available domains
  const availableDomains = gradeData?.domains ?? []

  // Scroll to the newest message
  useEffect(() => {
    bottomRef.current?.scrollIntoView({
      behavior: 'smooth'
    })
  }, [messages, selectedProblem])

  // --------------------
  // Find a math problem
  // --------------------
  async function handleFindProblem(e) {
    e.preventDefault()

    if (!selectedGrade || !selectedDomain) {
      setError('Please select a grade and math domain.')
      return
    }

    if (isLoading) return

    setIsLoading(true)
    setError('')

    try {
      // Retrieve a math problem
      const problem = await getProblem(
        selectedGrade,
        selectedDomain
      )

      if (!problem?._id) {
        throw new Error(
          'The backend did not return a valid question ID.'
        )
      }

      // Create a conversation associated with the problem
      const newConversationId = await createConversation(
        problem._id
      )

      if (!newConversationId) {
        throw new Error(
          'The backend did not return a conversation ID.'
        )
      }

      // Save problem and conversation
      setConversationId(newConversationId)
      setSelectedProblem(problem)
      setMessages([])
      setInput('')

      console.log('Conversation created:', newConversationId)

    } catch (err) {
      console.error('Problem selection error:', err)
      setError(err.message || 'Could not retrieve a problem.')
    } finally {
      setIsLoading(false)
    }
  }

  // --------------------
  // Send a message
  // --------------------
  async function handleSubmit(e) {
    e.preventDefault()

    const text = input.trim()

    if (!text) {
      setError('Please type a message before sending.')
      return
    }

    if (!conversationId || isLoading) return

    setError('')
    setIsLoading(true)

    // Display student message
    const studentMessage = {
      id: crypto.randomUUID(),
      sender: 'student',
      text
    }

    setMessages((prev) => [...prev, studentMessage])
    setInput('')

    try {
      // Send message to FastAPI
      const response = await sendMessage(
        conversationId,
        text
      )

      console.log('Tutor response:', response)

      // Extract tutor's reply
      const replyText = response.text

      if (typeof replyText !== 'string' || !replyText.trim()) {
        throw new Error(
          'The tutor returned an unexpected response.'
        )
      }

      const tutorMessage = {
        id: crypto.randomUUID(),
        sender: 'tutor',
        text: replyText
      }

      setMessages((prev) => [...prev, tutorMessage])

    } catch (err) {
      console.error('Message error:', err)
      setError(err.message || "The tutor couldn't respond.")
    } finally {
      setIsLoading(false)
    }
  }

  // --------------------
  // Interface
  // --------------------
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
                disabled={isLoading}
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
                disabled={!selectedGrade || isLoading}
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
                disabled={
                  !selectedGrade ||
                  !selectedDomain ||
                  isLoading
                }
              >
                {isLoading
                  ? 'Finding problem...'
                  : 'Find a Problem'}
              </button>

            </form>
          )}

          {error && (
            <p className="status error">{error}</p>
          )}

        </div>
      ) : (
        <>
          {/* Selected problem */}
          <div className="problem-card">
            <h2>Your Math Problem</h2>
            <p>{selectedProblem.statement}</p>
          </div>

          {/* Chat messages */}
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

          {/* Chat input */}
          <form
            className="chat-input"
            onSubmit={handleSubmit}
          >
            <input
              type="text"
              placeholder="Type your message..."
              value={input}
              disabled={isLoading}
              onChange={(e) => {
                setInput(e.target.value)
                setError('')
              }}
            />

            <button
              type="submit"
              disabled={
                isLoading ||
                !conversationId ||
                !input.trim()
              }
            >
              {isLoading ? 'Sending...' : 'Send'}
            </button>
          </form>
        </>
      )}
    </div>
  )
}

export default Conversation
