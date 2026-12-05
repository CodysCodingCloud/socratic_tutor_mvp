import { API_URL } from './apiConfig'

export async function getCurriculum() {
  const response = await fetch(`${API_URL}/common_core`)

  if (!response.ok) {
    throw new Error('Could not load curriculum')
  }

  return await response.json()
}

export async function getProblem(grade, domain) {
  const response = await fetch(
    `${API_URL}/get_question_data`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        grade,
        domain,
      }),
    }
  );

  if (!response.ok) {
    throw new Error('Could not retrieve a problem');
  }

  const data = await response.json();

  if (!data) {
    throw new Error('No problems found for this topic');
  }

  return data;
}