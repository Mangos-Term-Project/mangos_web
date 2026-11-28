import { useState } from 'react'
import '../styles/StorePage.css'
import { useLanguage } from '../i18n.jsx'

const storeItems = [
	{ id: 1, name: 'Catrina', price: 25, image: 'cat.png' },
	{ id: 2, name: 'Flippers', price: 25, image: 'fish.png' },
	{ id: 3, name: 'Matilda', price: 25, image: 'cow.png' },
	{ id: 4, name: 'Sammy', price: 30, image: 'snail.png' },
	{ id: 5, name: 'Penny', price: 35, image: 'pig.png' },
	{ id: 6, name: 'Humphry', price: 40, image: 'hamster.png' },
	{ id: 7, name: 'Carl', price: 50, image: 'croc.png' },
	{ id: 8, name: 'Daisy', price: 50, image: 'dog.png' },
	{ id: 9, name: 'Tweety', price: 50, image: 'chicken.png' },
	{ id: 10, name: 'Harry', price: 75, image: 'rabbit.png' },
	{ id: 11, name: 'Robert', price: 100, image: 'frog.png' },
	{ id: 12, name: 'Dorris', price: 100, image: 'dolphin.png' },
	{ id: 13, name: 'Ella', price: 125, image: 'elephant.png' },
	{ id: 14, name: 'Annabel', price: 150, image: 'horse.png' },
	{ id: 15, name: 'Teressa', price: 175, image: 'turtle.png' },
	{ id: 16, name: 'Penny', price: 200, image: 'penguin.png' },
	{ id: 17, name: 'Fred', price: 200, image: 'fox.png' },
	{ id: 18, name: 'Walter', price: 225, image: 'whale.png' },
	{ id: 19, name: 'Raulf', price: 250, image: 'tiger.png' },
	{ id: 20, name: 'Ophelia', price: 275, image: 'octopus.png' },
	{ id: 21, name: 'Winnie', price: 300, image: 'water buffalo.png' },
]

function StorePage({ coins, onPurchase, purchasedItems }) {
	const { t } = useLanguage()
	const [pendingItemId, setPendingItemId] = useState(null)
	const [purchaseMessage, setPurchaseMessage] = useState('')
	const [purchaseError, setPurchaseError] = useState(false)

	async function buyItem(item) {
		setPendingItemId(item.id)
		setPurchaseMessage('')
		setPurchaseError(false)
		try {
			await onPurchase(item)
			setPurchaseMessage(`${item.name} ${t('was added to your house.')}`)
		} catch (error) {
			setPurchaseMessage(t(error.message || 'Could not complete the purchase.'))
			setPurchaseError(true)
		} finally {
			setPendingItemId(null)
		}
	}

	return (
		<main className="store-page">
			<section aria-labelledby="store-title" className="store-window">
				<header className="store-heading">
					<h1 id="store-title">{t('The Store')}</h1>
					<p className="store-balance">{t('You have')} <strong>{coins}</strong> {t('coins')}</p>
				</header>
				<p aria-live="polite" className="store-purchase-message" role={purchaseError ? 'alert' : 'status'}>
					{purchaseMessage}
				</p>

				<div aria-label="Store items" className="store-grid">
					{storeItems.map((item) => {
						const isPurchased = purchasedItems.some((purchasedItem) => purchasedItem.id === item.id)
						const cannotAfford = coins < item.price
						return (
						<article aria-label={`${item.name}, ${item.price} coins`} className="store-item" key={item.id}>
							<div aria-label={`${item.name} image placeholder`} className="store-item-image" role="img">
								<span><img className="item-image" src={`${item.image}`}></img></span>
							</div>
							<div className="store-item-details">
								<h2>{item.name}</h2>
								<p className="store-item-price">
									<span aria-hidden="true" className="store-coin">●</span>
									<span>{item.price}</span>
									<span>{t('coins')}</span>
								</p>
							</div>
							<button
								className={`store-purchase-button${isPurchased ? ' is-purchased' : ''}`}
								disabled={isPurchased || cannotAfford || pendingItemId !== null}
								onClick={() => buyItem(item)}
								type="button"
							>
								{isPurchased ? t('In your house') : pendingItemId === item.id ? t('Buying…') : cannotAfford ? t('Need more coins') : t('Buy')}
							</button>
						</article>
						)
					})}
				</div>
				<div><span className="store-balance">{t('Icons courtesy of ')}<a href='https://iconarchive.com'>{t('https://iconarchive.com')}</a></span></div>
			</section>
		</main>
	)
}

export default StorePage
