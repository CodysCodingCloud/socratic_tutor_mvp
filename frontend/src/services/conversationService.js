const API_URL = 'http://localhost:8000';

export async function createConversation(questionId) {
  const token = sessionStorage.getItem('token');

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

export async function sendMessage(conversationId, message) {
  const token = sessionStorage.getItem('token')

  if (!token) {
    throw new Error('You need to sign in first.')
  }

  const response = await fetch(`${API_URL}/send_message`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({
      conversationId,
      message,
    }),
  })

  const data = await response.json()

  if (!response.ok) {
    throw new Error(
      typeof data.detail === 'string'
        ? data.detail
        : 'Could not send message.'
    )
  }

  return data
}