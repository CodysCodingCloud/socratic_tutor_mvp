
export async function getCurriculum() {
  const response = await fetch('http://localhost:8000/common_core')

  if (!response.ok) {
    throw new Error('Could not load curriculum')
  }

  return await response.json()
}
