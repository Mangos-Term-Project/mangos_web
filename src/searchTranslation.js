// Turns a picture search typed in Spanish or French into English without the
// online translator when we already know the answer: a vocabulary word
// ("libro" -> "book") or a suggested search the page showed translated
// ("soldados de uniforme" -> "soldiers in uniform"). Then the search gives
// exactly the same pictures as in English.
import { WORD_TRANSLATIONS } from './data/wordTranslations.js'

const ARTICLES = {
	es: ['el', 'la', 'los', 'las', 'un', 'una', 'unos', 'unas'],
	fr: ['le', 'la', 'les', 'un', 'une', 'des', 'du', 'de la'],
}

// Lowercase, no accents ("niño" and "nino" match), no punctuation or leading article.
function normalize(text, language) {
	let result = text.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '')
		.replace(/[^\p{L}\s']/gu, ' ').replace(/\s+/g, ' ').trim()
	result = result.replace(/^l'/, '')
	for (const article of ARTICLES[language] ?? []) {
		if (result.startsWith(`${article} `)) return result.slice(article.length + 1)
	}
	return result
}

const knownByLanguage = new Map()

function known(language) {
	if (!knownByLanguage.has(language)) {
		const map = new Map()
		for (const words of Object.values(WORD_TRANSLATIONS[language] ?? {})) {
			for (const [english, translations] of Object.entries(words)) {
				for (const translation of translations.split(',')) {
					const key = normalize(translation, language)
					// When two words share a translation ("hacer": do, make), the first listed wins.
					if (key && !map.has(key)) map.set(key, english)
				}
			}
		}
		knownByLanguage.set(language, map)
	}
	return knownByLanguage.get(language)
}

// Remembers a suggested search the page showed translated, so typing it gives the English search.
export function rememberTranslation(language, translated, english) {
	const key = normalize(translated ?? '', language)
	if (key && english && translated !== english) known(language).set(key, english)
}

// The English for a Spanish or French search, or null when it is not a word we know.
export function knownEnglish(text, language) {
	if (language === 'en') return null
	const map = known(language)
	const key = normalize(text, language)
	// Also try simple plurals: "libros", "livres", "chevaux" is left to the translator.
	for (const candidate of [key, key.replace(/es$/, ''), key.replace(/s$/, ''), key.replace(/x$/, '')]) {
		if (candidate && map.has(candidate)) return map.get(candidate)
	}
	return null
}
