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
        throw new Error(data.detail[0].msg);
    }

    return data;
}