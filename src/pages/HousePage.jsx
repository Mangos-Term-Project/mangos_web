import { Link } from 'react-router-dom'
import '../styles/HousePage.css'
import { useLanguage } from '../i18n.jsx'

const storeItems = [
	{ id: 1, name: 'Catrina', price: 25, image: 'cat.png' },
	{ id: 2, name: 'Flippers', price: 50, image: 'fish.png' },
	{ id: 3, name: 'Matilda', price: 75, image: 'cow.png' },
	{ id: 4, name: 'Sammy', price: 100, image: 'snail.png' },
	{ id: 5, name: 'Penny', price: 100, image: 'pig.png' },
	{ id: 6, name: 'Humphry', price: 125, image: 'hamster.png' },
	{ id: 7, name: 'Carl', price: 150, image: 'croc.png' },
	{ id: 8, name: 'Daisy', price: 175, image: 'dog.png' },
	{ id: 9, name: 'Tweety', price: 200, image: 'chicken.png' },
	{ id: 10, name: 'Harry', price: 1, image: 'rabbit.png' },
	{ id: 11, name: 'Robert', price: 250, image: 'frog.png' },
	{ id: 12, name: 'Dorris', price: 350, image: 'dolphin.png' },
	{ id: 13, name: 'Ella', price: 400, image: 'elephant.png' },
	{ id: 14, name: 'Annabel', price: 450, image: 'horse.png' },
	{ id: 15, name: 'Teressa', price: 500, image: 'turtle.png' },
	{ id: 16, name: 'Penny', price: 500, image: 'penguin.png' },
	{ id: 17, name: 'Fred', price: 600, image: 'fox.png' },
	{ id: 18, name: 'Walter', price: 700, image: 'whale.png' },
	{ id: 19, name: 'Raulf', price: 800, image: 'tiger.png' },
	{ id: 20, name: 'Ophelia', price: 900, image: 'octopus.png' },
	{ id: 21, name: 'Winnie', price: 1000, image: 'water buffalo.png' },
]

function HousePage({ accountName, items }) {
	const { t } = useLanguage()
	return (
		<main className="house-page">
			<section aria-labelledby="house-title" className="house-content">
				<header className="house-heading">
					{/*<p className="house-eyebrow">Your house</p>*/}
					<h1 id="house-title">{t('House of')} {accountName}</h1>
					<p className="house-item-count">{items.length} {t(items.length === 1 ? 'item' : 'items')}</p>
				</header>

				{items.length ? (
					<div aria-label="Items in your house" className="house-grid">
						{items.map((item) => (
							<article className="house-item" key={item.id}>
								<div aria-label={`${item.name}`} className="house-item-image" role="img">
									<span><img className="item-image" src={`${storeItems[item.id-1].image}`}></img></span>
								</div>
								<h2>{storeItems[item.id-1].name}</h2>
							</article>
						))}
					</div>
				) : (
					<div className="house-empty-state">
						<p>{t('Your house is waiting for its first pet.')}</p>
						<Link to="/store">{t('Browse the store')} <span aria-hidden="true">→</span></Link>
					</div>
				)}
			</section>
		</main>
	)
}

export default HousePage
