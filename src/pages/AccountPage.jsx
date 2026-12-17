import { useState } from 'react'
import '../styles/LoginPage.css'
import '../styles/AccountPage.css'
import { changePassword } from '../api/account.js'
import { useLanguage } from '../i18n.jsx'

// Account settings: change the password, or delete the account and all its data.
function AccountPage({ user, onDeleteAccount }) {
	const { t } = useLanguage()
	const [passwordMessage, setPasswordMessage] = useState('')
	const [passwordError, setPasswordError] = useState('')
	const [isChanging, setIsChanging] = useState(false)
	const [deleteError, setDeleteError] = useState('')
	const [isDeleting, setIsDeleting] = useState(false)
	const [confirmText, setConfirmText] = useState('')
	const confirmWord = user?.username ?? ''

	async function submitPasswordChange(event) {
		event.preventDefault()
		const form = event.currentTarget
		const data = new FormData(form)
		const newPassword = data.get('new-password')
		setPasswordMessage('')
		setPasswordError('')
		if (newPassword !== data.get('confirm-password')) {
			setPasswordError(t('The new passwords do not match.'))
			return
		}
		setIsChanging(true)
		try {
			await changePassword({ currentPassword: data.get('current-password'), newPassword })
			form.reset()
			setPasswordMessage(t('Your password was changed. Other devices were signed out.'))
		} catch (error) {
			setPasswordError(t(error.message))
		} finally {
			setIsChanging(false)
		}
	}

	async function submitDelete(event) {
		event.preventDefault()
		const data = new FormData(event.currentTarget)
		setDeleteError('')
		setIsDeleting(true)
		try {
			await onDeleteAccount({ password: data.get('delete-password') })
		} catch (error) {
			setDeleteError(t(error.message))
			setIsDeleting(false)
		}
	}

	return (
		<main className="account-page">
			<section aria-labelledby="account-title" className="login-panel account-panel">
				<p className="login-eyebrow">{t('Your account')}</p>
				<h1 id="account-title">{user?.username}</h1>
				<p className="login-description">{t('Change your password or delete your account.')}</p>

				<h2 className="account-section-title">{t('Change password')}</h2>
				<form className="login-form" onSubmit={submitPasswordChange}>
					<input autoComplete="username" hidden name="username" readOnly value={user?.username ?? ''} />
					<label htmlFor="current-password">{t('Current password')}</label>
					<input autoComplete="current-password" id="current-password" name="current-password" required type="password" />
					<label htmlFor="new-password">{t('New password')}</label>
					<input autoComplete="new-password" id="new-password" minLength={8} name="new-password" required type="password" />
					<label htmlFor="confirm-password">{t('Type the new password again')}</label>
					<input autoComplete="new-password" id="confirm-password" minLength={8} name="confirm-password" required type="password" />
					{passwordError && <p className="login-error" role="alert">{passwordError}</p>}
					{passwordMessage && <p className="account-success" role="status">{passwordMessage}</p>}
					<button className="login-submit" disabled={isChanging} type="submit">
						{isChanging ? t('Saving...') : t('Change password')}
					</button>
				</form>

				<div className="account-danger">
					<h2 className="account-section-title">{t('Delete account')}</h2>
					<p>{t('This deletes your account, flash cards, drawings, coins and pets for good. It cannot be undone.')}</p>
					<form className="login-form" onSubmit={submitDelete}>
						<label htmlFor="delete-confirm">{t('Type your username to confirm')}: <strong>{confirmWord}</strong></label>
						<input autoComplete="off" id="delete-confirm" onChange={(event) => setConfirmText(event.target.value)} required value={confirmText} />
						<label htmlFor="delete-password">{t('Password')}</label>
						<input autoComplete="current-password" id="delete-password" name="delete-password" required type="password" />
						{deleteError && <p className="login-error" role="alert">{deleteError}</p>}
						<button
							className="login-submit account-delete-button"
							disabled={isDeleting || confirmText.trim().toLowerCase() !== confirmWord}
							type="submit"
						>
							{isDeleting ? t('Deleting...') : t('Delete my account')}
						</button>
					</form>
				</div>
			</section>
		</main>
	)
}

export default AccountPage
