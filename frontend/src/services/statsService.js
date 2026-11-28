const API_URL = 'http://localhost:8000';

export async function getStats() {
  const token = sessionStorage.getItem('token');

  if (!token) {
    throw new Error('You need to sign in first.');
  }

  const response = await fetch(`${API_URL}/stats`, {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });

  const data = await response.json();

  if (!response.ok) {
    throw new Error(
      typeof data.detail === 'string'
        ? data.detail
        : 'Could not load your stats.'
    );
  }

  return data;
}
