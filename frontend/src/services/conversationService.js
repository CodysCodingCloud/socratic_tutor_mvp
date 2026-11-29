const API_URL = 'http://localhost:8000';

function getToken() {
  const token = localStorage.getItem('token')

  if (!token) {
    throw new Error('You need to sign in first.')
  }

  return token
}

// Read one response. The error has a `status` field, so that a caller can
// act on 401, 404, and 409 without reading the message text.
async function readJson(response, fallbackMessage) {
  const data = await response.json()

  if (!response.ok) {
    const error = new Error(
      typeof data.detail === 'string' ? data.detail : fallbackMessage
    )
    error.status = response.status
    throw error
  }

  return data
}

export async function createConversation(questionId) {
  const token = localStorage.getItem('token');

  if (!token) {
    throw new Error('You need to sign in first.');
  }

  const response = await fetch(`${API_URL}/conversations`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`,
    },
    body: JSON.stringify({
      questionId,
    }),
  });

  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || 'Could not create conversation.');
  }

  return data.conversationId;
}

// Send one student turn. `image` is a data URL, or null for a text message.
export async function sendMessage(conversationId, message, image = null) {
  const body = image ? { conversationId, message, image } : { conversationId, message }

  const response = await fetch(`${API_URL}/send_message`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${getToken()}`,
    },
    body: JSON.stringify(body),
  })

  return readJson(response, 'Could not send a message.')
}

// Return one conversation with its question, messages, and progress.
export async function fetchConversation(conversationId) {
  const response = await fetch(
    `${API_URL}/fetch_conversation/${conversationId}`,
    {
      headers: {
        Authorization: `Bearer ${getToken()}`,
      },
    }
  )

  return readJson(response, 'Could not load the conversation.')
}

// Return the conversations of the user that have a message, newest first.
// Each item has conversationId, statement, grade, answerStatus, chatAttemptNum,
// updatedAt, and closedReason.
export async function listConversations() {
  const response = await fetch(`${API_URL}/conversations`, {
    headers: {
      Authorization: `Bearer ${getToken()}`,
    },
  })

  return readJson(response, 'Could not load your conversations.')
}
