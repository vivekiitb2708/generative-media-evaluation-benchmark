// Set only after checking the recipient, currency and amount in the provider dashboard.
function checkoutURL(value) {
  if (typeof value !== 'string' || /\s/.test(value)) return null
  return /^https:\/\/(buy\.stripe\.com\/[A-Za-z0-9]+|www\.paypal\.com\/ncp\/payment\/[A-Z0-9]+)$/.test(value) ? value : null
}
function configurePilot(link, video) {
  const url = checkoutURL(link)
  const panel = document.getElementById('checkout')
  const agree = document.getElementById('agreed')
  const pay = document.getElementById('pay')
  panel.hidden = !url
  agree.checked = false
  function update() {
    pay.hidden = !url || !agree.checked
    if (pay.hidden) pay.removeAttribute('href')
    else pay.href = url
  }
  agree.onchange = update
  update()
  if (video) {
    document.getElementById('walkthrough').hidden = false
    document.getElementById('film').src = 'Fidelity-Demo.mp4'
  }
}
if (typeof module !== 'undefined') module.exports = checkoutURL
else configurePilot('', false)
