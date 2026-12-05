const API_URL = "http://localhost:8000";



export async function registerUser(userData) {
    const response = await fetch(`${API_URL}/register`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body:JSON.stringify(userData)
    });
    const data = await response.json();

    if (!response.ok) {
        const message =
            typeof data.detail === 'string'
                ? data.detail
                : data.detail?.[0]?.msg;

        throw new Error(message || 'Registration failed. Please try again.');
    }

    return data;
}

export async function loginUser(email, password) {
  const response = await fetch(`${API_URL}/login`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json'
    },
    body: JSON.stringify({ email, password })
  });

  const data = await response.json();

  if (!response.ok) {
    throw new Error(
      typeof data.detail === 'string'
        ? data.detail
        : 'Login failed. Please check your credentials.'
    );
  }

  return data;
}