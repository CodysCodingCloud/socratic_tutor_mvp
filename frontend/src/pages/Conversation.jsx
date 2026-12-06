import { Link, useNavigate, useParams } from 'react-router-dom'
import { useCallback, useEffect, useRef, useState } from 'react'
import './Conversation.css'

import {
  getCurriculum,
  getProblem
} from '../services/curriculumService'

import {
  createConversation,
  fetchConversation,
  sendMessage
} from '../services/conversationService'

// The image types and the size that the backend accepts.
const IMAGE_TYPES = ['image/png', 'image/jpeg', 'image/webp', 'image/gif']
const IMAGE_MAX_BYTES = 5 * 1024 * 1024

// Return a local id for one message. The id is used only as a React key.
// crypto.randomUUID exists only in secure contexts (HTTPS or localhost).
// Over plain HTTP, for example through a Tailscale IP, it is undefined.
let nextMessageId = 0
function newMessageId() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  nextMessageId += 1
  return `message-${Date.now()}-${nextMessageId}`
}

// Read one image file as the data URL that the backend accepts.
function readImage(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()

    reader.onload = () => resolve(reader.result)
    reader.onerror = () => reject(new Error('Could not read the image file.'))
    reader.readAsDataURL(file)
  })
}

function Conversation() {
  // --------------------
  // Chat state
  // --------------------
  // Each message is { id, sender, text, images }, where images is a list of
  // { dataUrl }.
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  // The image that the student attached and did not send yet: { dataUrl, name }.
  const [image, setImage] = useState(null)
  const [error, setError] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const bottomRef = useRef(null)
  const chatRef = useRef(null)
  const navigate = useNavigate()
  const { conversationId: routeConversationId } = useParams()
  const MAX_ATTEMPTS = 5
  const [answerStatus, setAnswerStatus] = useState('unanswered')
  const [attemptCount, setAttemptCount] = useState(0)
  // null, 'completed', or 'turn_limit_reached'. The server sets this value.
  const [closedReason, setClosedReason] = useState(null)

  const isCompleted = answerStatus === 'completed'
  const reachedAttemptLimit = attemptCount >= MAX_ATTEMPTS

  const isChatFinished = closedReason !== null || reachedAttemptLimit


  // --------------------
  // Problem selection
  // --------------------

  // Default to the student's registered grade,
  // but allow them to select another grade.
  const [selectedGrade, setSelectedGrade] = useState(() => {
    try {
      const user = JSON.parse(
        localStorage.getItem('user') || 'null'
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

  // A conversation is shown only when it is the one that the URL names.
  const showsConversation =
    selectedProblem !== null && conversationId === routeConversationId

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

  // --------------------
  // Conversation state from the server
  // --------------------

  // Copy the progress fields of one server response into the page state.
  const applyProgress = useCallback((data) => {
    if (typeof data.answerStatus === 'string') {
      setAnswerStatus(data.answerStatus)
    }

    if (
      Number.isInteger(data.answerAttemptNum) &&
      data.answerAttemptNum >= 0
    ) {
      setAttemptCount(data.answerAttemptNum)
    }

    setClosedReason(
      typeof data.closedReason === 'string' ? data.closedReason : null
    )
  }, [])

  // Show one conversation in the shape that GET /fetch_conversation returns.
  const applyConversation = useCallback((data, id) => {
    setConversationId(id)
    setSelectedProblem(data.question)
    setMessages(
      (data.messages ?? []).map((message) => ({
        id: newMessageId(),
        sender: message.sender,
        text: message.text,
        images: message.images ?? [],
      }))
    )
    applyProgress(data)
  }, [applyProgress])

  function resetConversation() {
    setSelectedProblem(null)
    setConversationId(null)
    setMessages([])
    setInput('')
    setImage(null)
    setAnswerStatus('unanswered')
    setAttemptCount(0)
    setClosedReason(null)
  }

  // The URL names the conversation. Load it from there, so that a refresh or
  // a link to /conversation/{id} returns to the same conversation.
  useEffect(() => {
    if (!routeConversationId) return

    let cancelled = false

    async function loadConversation() {
      setError('')

      try {
        const data = await fetchConversation(routeConversationId)
        if (!cancelled) applyConversation(data, routeConversationId)
      } catch (err) {
        if (cancelled) return

        if (err.status === 401) {
          navigate('/login', { replace: true })
        } else {
          // The conversation is unknown, belongs to another user, or its
          // question is gone. Return to the problem selection.
          navigate('/conversation', { replace: true })
          setError(
            err.status === 404
              ? 'This conversation is no longer available.'
              : err.message || 'Could not load the conversation.'
          )
        }
      }
    }

    loadConversation()

    return () => {
      cancelled = true
    }
  }, [routeConversationId, applyConversation, navigate])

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

      // The URL names the new conversation. The page loads it from there.
      navigate(`/conversation/${newConversationId}`)
    } catch (err) {
      console.error('Problem selection error:', err)
      setError(err.message || 'Could not retrieve a problem.')
    } finally {
      setIsLoading(false)
    }
  }


  // --------------------
  // Attach an image
  // --------------------
  async function handleImageSelected(e) {
    const file = e.target.files?.[0]
    // Clear the input, so that the same file can be selected again.
    e.target.value = ''

    if (!file) return

    setError('')

    if (!IMAGE_TYPES.includes(file.type)) {
      setError('Please choose a PNG, JPEG, WebP, or GIF image.')
      return
    }

    if (file.size > IMAGE_MAX_BYTES) {
      setError('The image must be at most 5 MB.')
      return
    }

    try {
      setImage({ dataUrl: await readImage(file), name: file.name })
    } catch (err) {
      setError(err.message || 'Could not read the image.')
    }
  }


  // --------------------
  // Send a message
  // --------------------
  async function handleSubmit(e) {
    e.preventDefault()

    const text = input.trim()

    if (!text && !image) {
      setError('Please type a message or attach an image before sending.')
      return
    }

    if (!conversationId || isLoading || isChatFinished) return

    setError('')
    setIsLoading(true)

    // Start the try block here, so that the finally block always clears
    // isLoading. Before, an error at this point left the page on
    // "Tutor is responding..." with no end.
    try {
      // Display the student message
      const studentMessage = {
        id: newMessageId(),
        sender: 'student',
        text,
        images: image ? [image] : []
      }

      setMessages((prev) => [...prev, studentMessage])
      setInput('')
      setImage(null)

      // Send message to FastAPI
      const response = await sendMessage(
        conversationId,
        text,
        image ? image.dataUrl : null
      )

      // Extract tutor's reply
      const replyText = response.text

      if (typeof replyText !== 'string' || !replyText.trim()) {
        throw new Error(
          'The tutor returned an unexpected response.'
        )
      }

      const tutorMessage = {
        id: newMessageId(),
        sender: 'tutor',
        text: replyText,
        images: []
      }

      setMessages((prev) => [...prev, tutorMessage])
      applyProgress(response)
    } catch (err) {
      if (err.status === 409) {
        // The server refused the turn. The conversation is closed, or a turn
        // is in progress in another tab. Show the state that the server has.
        await showSavedConversation()
      } else {
        console.error('Message error:', err)
        setError(err.message || "The tutor couldn't respond.")
      }
    } finally {
      setIsLoading(false)
    }
  }

  // Replace the page state with the stored conversation.
  async function showSavedConversation() {
    try {
      const data = await fetchConversation(conversationId)
      applyConversation(data, conversationId)
    } catch (err) {
      setError(err.message || 'Could not refresh the conversation.')
    }
  }

  function handleNewProblem() {
    resetConversation()
    setError('')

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

      {!showsConversation ? (
        routeConversationId ? (
          // The URL names a conversation that is not loaded yet.
          <div className="problem-selection">
            <p className="status" role="status">Loading your conversation...</p>
          </div>
        ) : (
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
        )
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
                {message.images.map((picture, index) => (
                  <img
                    key={index}
                    src={picture.dataUrl}
                    alt="Uploaded image"
                  />
                ))}
              </div>
            ))}

            <div ref={bottomRef} />
          </div>

          {isLoading && (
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
              ) : closedReason === 'turn_limit_reached' ? (
                <>
                  <h3>Time to Try Something New</h3>
                  <p>
                    You reached the turn limit on this problem.
                    You can try another problem or return to your dashboard.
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
              <div className="chat-input-row">
                <input
                  aria-label="Your message"
                  className="chat-text"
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
                    (!input.trim() && !image)
                  }
                >
                  {isLoading ? 'Sending...' : 'Send'}
                </button>
              </div>

              <div className="chat-input-row chat-input-tools">
                <label className="image-attach">
                  <input
                    type="file"
                    accept={IMAGE_TYPES.join(',')}
                    disabled={isLoading}
                    onChange={handleImageSelected}
                  />
                  Attach image
                </label>

                {image && (
                  <div className="image-preview">
                    <img src={image.dataUrl} alt="Image ready to send" />
                    <button type="button" onClick={() => setImage(null)}>
                      Remove image
                    </button>
                  </div>
                )}
              </div>
            </form>
          )}
        </>
      )}
    </div>
  )
}

export default Conversation
