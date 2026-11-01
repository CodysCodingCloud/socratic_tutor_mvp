
export function sendMessage(text) {
  return new Promise((resolve, reject) => {
    setTimeout(() => {
    
      // reject(new Error('Server unavailable'))
      resolve({ id: Date.now(), sender: 'tutor', text: 'You said: ' + text })
    }, 1000)
  })
}
