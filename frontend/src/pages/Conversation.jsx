
import { Link, useNavigate, useParams } from 'react-router-dom'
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
  const chatRef = useRef(null)
  const navigate = useNavigate()
  const { conversationId: routeConversationId } = useParams()
  const MAX_ATTEMPTS = 5
  const [answerStatus, setAnswerStatus] = useState('unanswered')
  const [attemptCount, setAttemptCount] = useState(0)

  const isCompleted = answerStatus === 'completed'
  const reachedAttemptLimit = attemptCount >= MAX_ATTEMPTS

  const isChatFinished = isCompleted || reachedAttemptLimit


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
    const chat = chatRef.current
    if (chat) chat.scrollTop = chat.scrollHeight
  }, [messages, selectedProblem])

  // --------------------
  // Find a math problem
  // --------------------
  
  async function handleFindProblem(e) {
    e.preventDefault()

    // Validate selection before requesting a problem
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
      setAnswerStatus('unanswered')
      setAttemptCount(0)

      // Update the URL with the conversation ID
      navigate(`/conversation/${newConversationId}`)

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

    if (!conversationId || isLoading || isChatFinished) return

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
      if (typeof response.answerStatus === 'string') {
        setAnswerStatus(response.answerStatus)
      }

      if (
        Number.isInteger(response.answerAttemptNum) &&
        response.answerAttemptNum >= 0
      ) {
        setAttemptCount(response.answerAttemptNum)
      }

    } catch (err) {
      console.error('Message error:', err)
      setError(err.message || "The tutor couldn't respond.")
    } finally {
      setIsLoading(false)
    }
  }

  function handleNewProblem() {
    // Clear the current problem
    setSelectedProblem(null)
    setConversationId(null)

    // Reset chat
    setMessages([])
    setInput('')
    setError('')

    // Reset progress
    setAnswerStatus('unanswered')
    setAttemptCount(0)

    // Return to the problem selection page
    navigate('/conversation')
  }

  // --------------------
  // Interface
  // --------------------
  return (
    <div className="conversation-page">

      <header className="conversation-header">
        <div>
            <h1>✦ Socratic </h1>
          <p className="conversation-subtitle">Big ideas start with little steps!</p>
        </div>
        <nav className="conversation-header-actions" aria-label="Conversation navigation">
          <Link className="dashboard-link" to="/dashboard">Dashboard</Link>
        </nav>
      </header>

      {!selectedProblem ? (
        <div className="problem-selection">

          <h2>⭐ Pick your next challenge!</h2>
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
            <div className="problem-card-heading">
              <h2>✏️ Your Math Challenge</h2>
              <button type="button" className="change-problem" onClick={handleNewProblem} disabled={isLoading}>
                New problem
              </button>
            </div>
            <p>{selectedProblem.statement}</p>
          </div>

          {/* Chat messages */}
          <div className="chat" ref={chatRef} role="log" aria-label="Conversation messages" aria-live="polite" aria-relevant="additions">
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

          {isLoading && selectedProblem && (
            <p className="status" role="status">Tutor is responding...</p>
          )}

          {error && (
            <p className="status error">{error}</p>
          )}

          <div className="conversation-progress">
            {attemptCount > 0 || isChatFinished ? (
              <span>Attempts: {attemptCount} / {MAX_ATTEMPTS}</span>
            ) : (
              <span>🌟 Practice at your own pace</span>
            )}
          </div>

          {/* When finished, replace the input with navigation options. */}
          {isChatFinished ? (
            <div className="conversation-finished" role="status">
              {isCompleted ? (
                <>
                  <h3>Problem Completed!</h3>
                  <p>
                    Great work! You finished this problem and
                    explained your reasoning.
                  </p>
                </>
              ) : (
                <>
                  <h3>Time to Try Something New</h3>
                  <p>
                    You've reached five attempts on this problem.
                    You can try another problem or return to your dashboard.
                  </p>
                </>
              )}

              <div className="completion-actions">
                <button type="button" onClick={handleNewProblem}>
                  Try Another Problem
                </button>
                <Link to="/dashboard">Back to Dashboard</Link>
              </div>
            </div>
          ) : (
            <form className="chat-input" onSubmit={handleSubmit}>
              <input
                aria-label="Your message"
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
          )}
        </>
      )}
    </div>
  )
}

export default Conversation
