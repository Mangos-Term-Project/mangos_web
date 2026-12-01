import { request } from './client.js'

// Same rule as the API (api/email_service.py).
const EMAIL_PATTERN = /^[^@\s]{1,64}@[^@\s]{1,189}\.[^@\s.]{2,63}$/

export function isValidEmail(email) {
	return email.length <= 254 && EMAIL_PATTERN.test(email)
}

export function getAccount() {
	return request('/api/account')
}

// Sends a code to this email (also used to resend, or to change the email).
export function requestEmailCode(email) {
	return request('/api/account/email', { method: 'POST', body: { email } })
}

export function verifyEmailCode(code) {
	return request('/api/account/email/verify', { method: 'POST', body: { code } })
}
