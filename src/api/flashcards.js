import { request } from './client.js'

export function getNextWord() {
	return request('/api/words/next')
}

export function getFlashCards() {
	return request('/api/flashcards')
}

// One of your own cards with its word's meanings and suggested searches (for editing).
export function getFlashCard(id) {
	return request(`/api/flashcards/${encodeURIComponent(id)}`)
}

export function getFlashCardSets() {
	return request('/api/flashcard-sets')
}

// Replaces the drawing on one of your own flash cards; nothing else changes.
export function updateFlashCardDrawing({ id, drawing }) {
	return request(`/api/flashcards/${encodeURIComponent(id)}`, {
		method: 'PUT',
		body: { drawing },
	})
}

export function saveFlashCard({ wordId, drawing, setId }) {
	return request('/api/flashcards', {
		method: 'POST',
		body: { word_id: wordId, drawing, set_id: setId },
	})
}
