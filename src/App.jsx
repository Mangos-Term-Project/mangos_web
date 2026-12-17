import { useEffect, useState } from 'react'
import { Navigate, Route, Routes, useNavigate } from 'react-router-dom'
import LandingPage from './pages/LandingPage.jsx'
import LoginPage from './pages/LoginPage.jsx'
import CreateAccountPage from './pages/CreateAccountPage.jsx'
import MemberPage from './pages/MemberPage.jsx'
import HousePage from './pages/HousePage.jsx'
import DrawPage from './pages/DrawPage.jsx'
import QuizPage from './pages/QuizPage.jsx'
import StorePage from './pages/StorePage.jsx'
import VerifyEmailPage from './pages/VerifyEmailPage.jsx'
import AccountPage from './pages/AccountPage.jsx'
import NavBar from './components/NavBar.jsx'
import LanguageSelector from './components/LanguageSelector.jsx'
import { LanguageProvider } from './i18n.jsx'
import { getAuthConfig, getCurrentUser, login, logout, register } from './api/auth.js'
import { getStorePurchases, purchaseStoreItem, recordCardReview, recordCorrectQuizAnswer } from './api/economy.js'
import { deleteAccount } from './api/account.js'
import { getFlashCards, getFlashCardSets } from './api/flashcards.js'
import './App.css'

// While the server requires email verification, an unverified account can only
// use the verify page (the learning endpoints refuse it).
function needsEmail(account) {
  return Boolean(account?.email_required && !account.email_verified)
}

function AppContent() {
  const navigate = useNavigate()
  const [user, setUser] = useState(null)
  const [authChecked, setAuthChecked] = useState(false)
  const [emailRequired, setEmailRequired] = useState(false)
  const [signUpEmailError, setSignUpEmailError] = useState('')
  const [purchasedItems, setPurchasedItems] = useState([])
  const [flashCards, setFlashCards] = useState([])
  const [flashCardSets, setFlashCardSets] = useState([])
  const [flashCardError, setFlashCardError] = useState('')
  const isLoggedIn = user !== null
  const mustVerify = needsEmail(user)
  const memberHome = mustVerify ? '/verify-email' : '/home'

  useEffect(() => {
    let cancelled = false

    const configLoaded = getAuthConfig()
      .then((config) => {
        if (!cancelled) setEmailRequired(Boolean(config?.email_verification_required))
      })
      .catch(() => {})

    getCurrentUser()
      .then(async (currentUser) => {
        if (cancelled) return
        setUser(currentUser)
        if (needsEmail(currentUser)) return
        try {
          const [savedFlashCards, savedFlashCardSets] = await Promise.all([
            getFlashCards(),
            getFlashCardSets(),
          ])
          if (cancelled) return
          setFlashCardSets(Array.isArray(savedFlashCardSets) ? savedFlashCardSets : [])
          // The API is scoped to the authenticated user. Never merge browser-wide
          // cached cards here: they make another account look already completed.
          setFlashCards(Array.isArray(savedFlashCards) ? savedFlashCards : [])
        } catch (error) {
          if (!cancelled) setFlashCardError(error.message)
        }
      })
      .catch(() => {
        if (!cancelled) setUser(null)
      })
      .finally(async () => {
        await configLoaded
        if (!cancelled) setAuthChecked(true)
      })

    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    if (!user?.user_id || mustVerify) return undefined
    let cancelled = false
    getStorePurchases()
      .then((items) => {
        if (!cancelled) setPurchasedItems(items)
      })
      .catch((error) => {
        if (!cancelled) console.error('Could not load store purchases:', error)
      })
    return () => {
      cancelled = true
    }
  }, [user?.user_id, mustVerify])

  async function handleLogin(credentials) {
    const loggedInUser = await login(credentials)
    setUser(loggedInUser)
    if (needsEmail(loggedInUser)) {
      navigate('/verify-email')
      return
    }
    await loadAccountFlashcards()
    navigate('/home')
  }

  async function handleCreateAccount(details) {
    const createdUser = await register(details)
    // The account exists even if the code email failed; the verify page can send another.
    setSignUpEmailError(createdUser.email_code?.sent === false ? createdUser.email_code.detail : '')
    setUser(createdUser)
    if (needsEmail(createdUser)) {
      navigate('/verify-email')
      return
    }
    await loadAccountFlashcards()
    navigate('/home')
  }

  async function handleEmailVerified() {
    await loadAccountFlashcards()
    setSignUpEmailError('')
    setUser((currentUser) => currentUser ? { ...currentUser, email_verified: true } : currentUser)
    navigate('/home')
  }

  async function loadAccountFlashcards() {
    setFlashCardError('')
    try {
      const [savedFlashCards, savedFlashCardSets] = await Promise.all([
        getFlashCards(),
        getFlashCardSets(),
      ])
      setFlashCards(Array.isArray(savedFlashCards) ? savedFlashCards : [])
      setFlashCardSets(Array.isArray(savedFlashCardSets) ? savedFlashCardSets : [])
    } catch (error) {
      setFlashCards([])
      setFlashCardSets([])
      setFlashCardError(error.message)
    }
  }

  async function handlePurchase(item) {
    const result = await purchaseStoreItem(item.id)
    setUser((currentUser) => currentUser ? { ...currentUser, coins: result.coins } : currentUser)
    setPurchasedItems((currentItems) => currentItems.some((purchasedItem) => purchasedItem.id === result.item.id)
      ? currentItems
      : [...currentItems, result.item])
    return result.item
  }

  async function handleCorrectQuizAnswer(answer) {
    const result = await recordCorrectQuizAnswer(answer)
    setUser((currentUser) => currentUser ? { ...currentUser, coins: result.coins } : currentUser)
    return result
  }

  // Reviewing a card pays a coin the first time each day.
  async function handleReviewCard(flashCardId) {
    const result = await recordCardReview(flashCardId)
    setUser((currentUser) => currentUser ? { ...currentUser, coins: result.coins } : currentUser)
    return result
  }

  function handleSaveFlashCard(flashCard) {
    // Making a card pays coins once (the server returns the new balance).
    if (typeof flashCard.coins === 'number') {
      setUser((currentUser) => currentUser ? { ...currentUser, coins: flashCard.coins } : currentUser)
    }
    const nextFlashCards = [...flashCards, flashCard]
    setFlashCards(nextFlashCards)
    if (flashCard.setId) {
      setFlashCardSets((currentSets) => {
        const existingSet = currentSets.find((set) => set.id === flashCard.setId)
        if (!existingSet) {
          return [...currentSets, {
            id: flashCard.setId,
            name: flashCard.setName || 'My Flash Cards',
            status: flashCard.setStatus || 'in_progress',
            flashCards: [flashCard],
          }]
        }
        return currentSets.map((set) => set.id === flashCard.setId
          ? {
              ...set,
              status: flashCard.setStatus || set.status,
              flashCards: [...set.flashCards, flashCard],
            }
          : set)
      })
    }
    setFlashCardError('')
  }

  // An edited card keeps its place; only its drawing changes (home review and quiz too).
  function handleUpdateFlashCard(updatedCard) {
    const withNewDrawing = (card) => card.id === updatedCard.id ? { ...card, drawing: updatedCard.drawing } : card
    setFlashCards((currentCards) => currentCards.map(withNewDrawing))
    setFlashCardSets((currentSets) => currentSets.map((set) => ({ ...set, flashCards: set.flashCards.map(withNewDrawing) })))
  }

  async function handleSignOut() {
    try {
      await logout()
    } catch (error) {
      console.error('Sign out failed:', error)
    }
    setUser(null)
    setSignUpEmailError('')
    setPurchasedItems([])
    setFlashCards([])
    setFlashCardSets([])
    navigate('/')
  }

  // The server deletes the account, its data and every session; then the app forgets it too.
  async function handleDeleteAccount({ password }) {
    await deleteAccount({ password })
    setUser(null)
    setSignUpEmailError('')
    setPurchasedItems([])
    setFlashCards([])
    setFlashCardSets([])
    navigate('/', { replace: true })
  }

  function requireLogin(element) {
    if (!isLoggedIn) return <Navigate to="/" replace />
    return mustVerify ? <Navigate to="/verify-email" replace /> : element
  }

  function guestOnly(element) {
    return isLoggedIn ? <Navigate to={memberHome} replace /> : element
  }

  function verifyEmailRoute() {
    if (!isLoggedIn) return <Navigate to="/" replace />
    if (!mustVerify) return <Navigate to="/home" replace />
    return <VerifyEmailPage initialError={signUpEmailError} onSignOut={handleSignOut} onVerified={handleEmailVerified} />
  }

  if (!authChecked) {
    return (
      <main className="app">
        <p className="app-loading" role="status">Loading...</p>
        <LanguageSelector />
      </main>
    )
  }

  return (
    <main className="app">
      <LanguageSelector />
      <NavBar
        onSignOut={handleSignOut}
        onLogin={() => navigate('/login')}
        onCreateAccount={() => navigate('/create-account')}
        isLoggedIn={isLoggedIn}
        canLearn={!mustVerify}
        coinBalance={user?.coins ?? 0}
      />

      <Routes>
        <Route path="/" element={<LandingPage onStartLearning={() => navigate('/login')} />} />
        <Route path="/login" element={guestOnly(<LoginPage onSubmit={handleLogin} />)} />
        <Route path="/create-account" element={guestOnly(
          <CreateAccountPage emailRequired={emailRequired} onSubmit={handleCreateAccount} />,
        )} />
        <Route path="/verify-email" element={verifyEmailRoute()} />
        <Route path="/home" element={requireLogin(
          <MemberPage flashCardSets={flashCardSets} flashCardError={flashCardError} onReviewCard={handleReviewCard} />,
        )} />
        <Route path="/house" element={requireLogin(<HousePage accountName={user?.username} items={purchasedItems} />)} />
        <Route path="/draw" element={requireLogin(
          <DrawPage onSaveFlashCard={handleSaveFlashCard} />,
        )} />
        <Route path="/draw/edit/:cardId" element={requireLogin(
          <DrawPage
            flashCards={flashCards}
            key="edit"
            onSaveFlashCard={handleSaveFlashCard}
            onUpdateFlashCard={handleUpdateFlashCard}
          />,
        )} />
        <Route path="/quiz/:setId?" element={requireLogin(
          (flashCardSets ?? []).some((set) => set.status === 'in_review')
            ? <QuizPage flashCardSets={flashCardSets} onCorrectAnswer={handleCorrectQuizAnswer} />
            : <Navigate to="/home" replace />,
        )} />
        <Route path="/account" element={requireLogin(
          <AccountPage onDeleteAccount={handleDeleteAccount} user={user} />,
        )} />
        <Route path="/store" element={requireLogin(
          <StorePage coins={user?.coins ?? 0} onPurchase={handlePurchase} purchasedItems={purchasedItems} />,
        )} />
        <Route path="*" element={<Navigate to={isLoggedIn ? memberHome : '/'} replace />} />
      </Routes>
    </main>
  )
}

function App() {
  return (
    <LanguageProvider>
      <AppContent />
    </LanguageProvider>
  )
}

export default App
