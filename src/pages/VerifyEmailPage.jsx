import { useEffect, useState } from 'react'
import { getAccount, isValidEmail, requestEmailCode, verifyEmailCode } from '../api/account.js'
import { useLanguage } from '../i18n.jsx'
import '../styles/CreateAccountPage.css'
import '../styles/VerifyEmailPage.css'

// Shown instead of the rest of the app until the account's email is verified.
// The server enforces expiry, single use, attempt and resend limits; this page
// only shows its answers. `initialError` is a sign-up email that failed to send.
function VerifyEmailPage({ initialError = '', onVerified, onSignOut }) {
	const { t } = useLanguage()
	const [step, setStep] = useState('loading') // 'loading' | 'email' | 'code'
	const [sentTo, setSentTo] = useState('')
	const [email, setEmail] = useState('')
	const [code, setCode] = useState('')
	const [waitSeconds, setWaitSeconds] = useState(0)
	const [error, setError] = useState(initialError)
	const [notice, setNotice] = useState('')
	const [isBusy, setIsBusy] = useState(false)

	useEffect(() => {
		let cancelled = false
		getAccount()
			.then(({ email: status }) => {
				if (cancelled) return
				setWaitSeconds(status.resend_wait_seconds)
				if (status.code_active) {
					setSentTo(status.pending_email_masked)
					setStep('code')
				} else {
					setStep('email')
				}
			})
			.catch((loadError) => {
				if (cancelled) return
				setError(loadError.message)
				setStep('email')
			})
		return () => {
			cancelled = true
		}
	}, [])

	useEffect(() => {
		if (waitSeconds <= 0) return undefined
		const timer = window.setTimeout(() => setWaitSeconds((seconds) => seconds - 1), 1000)
		return () => window.clearTimeout(timer)
	}, [waitSeconds])

	async function sendCode(address) {
		setIsBusy(true)
		setError('')
		setNotice('')
		try {
			const result = await requestEmailCode(address)
			setSentTo(result.email_masked)
			setWaitSeconds(result.resend_wait_seconds)
			setCode('')
			setNotice('A new code is on its way.')
			setStep('code')
		} catch (sendError) {
			setError(sendError.message)
		} finally {
			setIsBusy(false)
		}
	}

	function handleEmailSubmit(event) {
		event.preventDefault()
		const address = email.trim()
		if (!isValidEmail(address)) {
			setError('Please enter a valid email address.')
			return
		}
		sendCode(address)
	}

	async function handleCodeSubmit(event) {
		event.preventDefault()
		setIsBusy(true)
		setError('')
		setNotice('')
		try {
			await verifyEmailCode(code)
			onVerified()
		} catch (verifyError) {
			setError(verifyError.message)
			setIsBusy(false)
		}
	}

	const waitNote = waitSeconds > 0 && (
		<p className="verify-email-wait" role="status">
			{t('You can ask for a new code in')} {waitSeconds} {t('seconds')}
		</p>
	)
	const errorNote = error && (
		<p className="password-error" id="verify-email-error" role="alert">{t(error)}</p>
	)

	return (
		<main className="create-account-page">
			<section aria-labelledby="verify-email-title" className="create-account-panel">
				<p className="create-account-eyebrow">{t('One more step')}</p>
				<h1 id="verify-email-title">{step === 'email' ? t('Add your email') : t('Check your email')}</h1>

				{step === 'loading' && <p className="create-account-description" role="status">{t('Loading...')}</p>}

				{step === 'code' && (
					<>
						<p className="create-account-description verify-email-sent">
							{t('We sent a 6-digit code to')} <strong>{sentTo}</strong>
							<br />
							{t("If you used a parent's, guardian's or teacher's email, ask them for the code.")}
						</p>
						<form className="create-account-form" onSubmit={handleCodeSubmit}>
							<label htmlFor="verify-code">{t('Verification code')}</label>
							<input
								aria-describedby={error ? 'verify-email-error' : undefined}
								autoComplete="one-time-code"
								className="verify-email-code"
								id="verify-code"
								inputMode="numeric"
								maxLength={6}
								onChange={(event) => setCode(event.target.value.replace(/\D/g, ''))}
								pattern="\d{6}"
								required
								value={code}
							/>
							{notice && <p className="verify-email-notice" role="status">{t(notice)}</p>}
							{errorNote}
							<button className="create-account-submit" disabled={isBusy || code.length !== 6} type="submit">
								{isBusy ? t('Checking...') : t('Verify')}
							</button>
						</form>
						<div className="verify-email-actions">
							<button
								className="verify-email-secondary"
								disabled={isBusy || waitSeconds > 0}
								onClick={() => sendCode(undefined)}
								type="button"
							>
								{t('Send a new code')}
							</button>
							<button
								className="verify-email-secondary"
								disabled={isBusy}
								onClick={() => {
									setError('')
									setNotice('')
									setStep('email')
								}}
								type="button"
							>
								{t('Use a different email')}
							</button>
						</div>
						{waitNote}
					</>
				)}

				{step === 'email' && (
					<>
						<p className="create-account-description">
							{t('Add an email address to start using Mangos.')}
						</p>
						<form className="create-account-form" onSubmit={handleEmailSubmit}>
							<label htmlFor="verify-email">{t('Email address')}</label>
							<input
								aria-describedby="verify-email-help"
								autoComplete="email"
								id="verify-email"
								inputMode="email"
								maxLength={254}
								onChange={(event) => {
									setEmail(event.target.value)
									if (error) setError('')
								}}
								placeholder="name@example.com"
								required
								type="email"
								value={email}
							/>
							<p className="create-account-help" id="verify-email-help">
								{t("Yours, or a parent's, guardian's or teacher's. We will send a 6-digit code to it.")}
							</p>
							{errorNote}
							<button className="create-account-submit" disabled={isBusy || waitSeconds > 0} type="submit">
								{isBusy ? t('Sending...') : t('Send code')}
							</button>
						</form>
						{sentTo && (
							<div className="verify-email-actions">
								<button
									className="verify-email-secondary"
									disabled={isBusy}
									onClick={() => {
										setError('')
										setStep('code')
									}}
									type="button"
								>
									{t('Cancel')}
								</button>
							</div>
						)}
						{waitNote}
					</>
				)}

				<button className="verify-email-signout" onClick={onSignOut} type="button">
					{t('Sign out')}
				</button>
			</section>
		</main>
	)
}

export default VerifyEmailPage
