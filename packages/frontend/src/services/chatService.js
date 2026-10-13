// Fake backend. When a real server exists, rewrite only the inside of sendMessage
// (same name, same return shape: { id, sender, text }) and the page won't change.
export function sendMessage(text) {
  return new Promise((resolve, reject) => {
    setTimeout(() => {
      // To test the error UI, swap resolve(...) for:
      // reject(new Error('Server unavailable'))
      resolve({ id: Date.now(), sender: 'tutor', text: 'You said: ' + text })
    }, 1000)
  })
}
