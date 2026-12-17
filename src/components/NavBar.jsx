import { FaHome, FaStore, FaUserCircle } from "react-icons/fa";
import { Link, NavLink } from 'react-router-dom'
import { useLanguage } from '../i18n.jsx'
import '../styles/NavBar.css'

// canLearn is false while the account still has to verify its email: only Sign out shows.
function NavBar({ onSignOut, onLogin, onCreateAccount, isLoggedIn, canLearn = true, coinBalance = 0 }) {
  const { t } = useLanguage()

  return (
    <header className="header">
      <div className="primary-navigation">
        <Link aria-label="Mangos home" className="brand-mark" to={isLoggedIn ? '/home' : '/'}>
          <span aria-hidden="true" className="brand-fruit">🥭</span>
          <span>Mangos</span>
        </Link>

        {isLoggedIn && canLearn && (
          <nav aria-label="Main navigation" className="main-nav">
            <NavLink aria-label="House" className="nav-icon-button" to="/house">
              <FaHome className="nav-icon" />
              <span>{t('House')}</span>
            </NavLink>
            <NavLink aria-label="Store" className="nav-icon-button" to="/store">
              <FaStore className="nav-icon" />
              <span>{t('Store')}</span>
            </NavLink>
            <NavLink aria-label="Account" className="nav-icon-button" to="/account">
              <FaUserCircle className="nav-icon" />
              <span>{t('Account')}</span>
            </NavLink>
          </nav>
        )}
      </div>

      <nav aria-label="Account" className="account-actions">
        {isLoggedIn ?
          <>
            {canLearn && (
              <span aria-label={`${coinBalance} coins`} className="coin-balance" role="status">
                <span aria-hidden="true" className="coin-balance-icon">●</span>
                <span>{coinBalance}</span>
                <span className="coin-balance-label">{t('coins')}</span>
              </span>
            )}
            <button className="signout-button" onClick={onSignOut} type="button">
              {t('Sign out')}
            </button>
          </>
        :
          <>        
            <button className="login-button" onClick={onLogin} type="button">
              {t('Log in')}
            </button>
            <button className="create-account-button" onClick={onCreateAccount} type="button">
              {t('Create an account')}
            </button>
          </>
        }
      </nav>
    </header>
  )
}

export default NavBar