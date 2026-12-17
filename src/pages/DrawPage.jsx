import { useEffect, useMemo, useRef, useState } from 'react'
import { FaSearch } from "react-icons/fa";
import { useNavigate, useParams } from 'react-router-dom'
import { DEFINITION_TRANSLATIONS } from '../data/definitionTranslations.js'
import { getFlashCard, getNextWord, saveFlashCard as saveFlashCardRequest, updateFlashCardDrawing } from '../api/flashcards.js'
import { translateDefinition, translateSearchToEnglish, useLanguage } from '../i18n.jsx'
import { knownEnglish } from '../searchTranslation.js'
import '../styles/DrawPage.css'

function getDrawingCursor(tool, brushSize) {
	if (tool === 'eraser') {
		const diameter = Math.max(2, brushSize)
		const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${diameter}px" height="${diameter}px" viewBox="0 0 100 100"><circle cx="50" cy="50" r="46" fill="none" stroke="#2f241b" stroke-width="8"/></svg>`
		return `url("data:image/svg+xml,${encodeURIComponent(svg)}") ${diameter / 2} ${diameter / 2}, crosshair`
	}
	return 'crosshair'
}

function DrawPage({ onSaveFlashCard, onUpdateFlashCard, flashCards = [] }) {
	const { language, t } = useLanguage()
	const navigate = useNavigate()
	// /draw/edit/:cardId edits a saved card's drawing; /draw makes new cards.
	const { cardId } = useParams()
	const isEditing = Boolean(cardId)
	const editingCard = isEditing ? flashCards.find((card) => card.id === cardId) ?? null : null
	const [search, setSearch] = useState('')
	const [images, setImages] = useState(null)
	const [searchMessage, setSearchMessage] = useState('')
	const [isSearching, setIsSearching] = useState(false)
	const [enlargedImage, setEnlargedImage] = useState(null)
	// Hand-picked pictures for the current word (checked for meaning and for young learners).
	const [picked, setPicked] = useState(null)
	const [resultsArePicked, setResultsArePicked] = useState(false)
	const [searchGroups, setSearchGroups] = useState(null)
	// The English words a Spanish or French search was turned into, shown to the learner.
	const [searchedFor, setSearchedFor] = useState('')
	// A misspelled search ("scorebord") shows the closest word's pictures and says which word.
	const [searchWasCorrected, setSearchWasCorrected] = useState(false)
	const searchRequest = useRef(null)
	const enlargeDialogRef = useRef(null)
	const setCompletedDialogRef = useRef(null)

	useEffect(() => () => searchRequest.current?.abort(), [])

	useEffect(() => {
		const dialog = enlargeDialogRef.current
		if (!dialog) return
		if (enlargedImage && !dialog.open) dialog.showModal()
		if (!enlargedImage && dialog.open) dialog.close()
	}, [enlargedImage])

	function closeEnlargedImage() {
		setEnlargedImage(null)
	}

	// The enlarged picture's caption (Pixabay's English tags), in the learner's language.
	const [translatedCaption, setTranslatedCaption] = useState(null)
	useEffect(() => {
		const description = enlargedImage?.description
		if (!description || language === 'en') return undefined
		let cancelled = false
		translateDefinition(description, language).then((text) => {
			if (!cancelled) setTranslatedCaption({ description, language, text })
		})
		return () => { cancelled = true }
	}, [enlargedImage, language])
	const enlargedCaption = translatedCaption?.description === enlargedImage?.description && translatedCaption?.language === language
		? translatedCaption.text
		: enlargedImage?.description

	function closeOnBackdropClick(event) {
		// Clicks on the dialog's own box (outside its content) land on the backdrop.
		if (event.target === event.currentTarget) closeEnlargedImage()
	}

	async function searchPictures(event) {
		event.preventDefault()
		const typed = search.trim()
		setSearchedFor('')
		if (!typed || language === 'en') {
			runSearch(typed, 'all')
			return
		}
		// "soldados" or "soldats" search for "soldiers": the same pictures and safety checks as English.
		setIsSearching(true)
		// Vocabulary words and translated suggestions are looked up; anything else goes to the translator.
		const english = knownEnglish(typed, language) ?? await translateSearchToEnglish(typed, language)
		// The typed words go along too: the server checks them in case the translation is wrong.
		runSearch(english, 'all', typed)
	}

	// Verbs and adjectives are often clearer as illustrations than as photos.
	function searchSuggestion(hint) {
		setSearch(hint.searchPhrase)
		setSearchedFor('')
		// A meaning with hand-picked pictures shows those, not an open search.
		const pickedGroup = pickedGroups?.find((group) => group.part === hint.partOfSpeech && (group.sense ?? 0) === (hint.sense ?? 0))
		if (pickedGroup) {
			searchRequest.current?.abort()
			setEnlargedImage(null)
			setSearchMessage('')
			setIsSearching(false)
			setImages(pickedGroup.images)
			setResultsArePicked(true)
			setSearchGroups(null)
			return
		}
		runSearch(hint.searchPhrase, hint.partOfSpeech === 'noun' ? 'all' : 'illustration')
	}

	async function runSearch(query, type, typed = '') {
		if (!query) return
		searchRequest.current?.abort()
		const controller = new AbortController()
		searchRequest.current = controller
		setIsSearching(true)
		setEnlargedImage(null)
		setImages(null)
		setResultsArePicked(false)
		setSearchGroups(null)
		setSearchMessage('')
		try {
			const params = new URLSearchParams({ q: query, image_type: type })
			if (typed) {
				params.set('typed', typed)
				params.set('lang', language)
			}
			const response = await fetch(`/api/images/search?${params}`, {
				credentials: 'same-origin', signal: controller.signal,
			})
			const data = await response.json().catch(() => null)
			if (!response.ok) throw new Error(typeof data?.detail === 'string'
				? data.detail : 'Picture search is unavailable. Please try again.')
			if (!Array.isArray(data?.images)) throw new Error('Picture search is unavailable. Please try again.')
			if (!controller.signal.aborted) {
				setImages(data.images)
				// For a Spanish or French search, show the English words the server searched.
				if (typed && typeof data.searched === 'string' && data.searched !== typed.toLowerCase()) setSearchedFor(data.searched)
				setSearchWasCorrected(Boolean(data.corrected))
				if (data.corrected && typeof data.searched === 'string') setSearchedFor(data.searched)
				setResultsArePicked(Boolean(data.picked))
				setSearchGroups(data.picked && Array.isArray(data.groups) && data.groups.length > 1 ? data.groups : null)
			}
		} catch (error) {
			if (!controller.signal.aborted) setSearchMessage(error.message || 'Could not load pictures.')
		} finally {
			if (!controller.signal.aborted) setIsSearching(false)
		}
	}
	const [saveMessage, setSaveMessage] = useState('')
	const [wordError, setWordError] = useState('')
	const [currentWord, setCurrentWord] = useState(null)
	// Editing a saved card: its word is already known, so nothing loads.
	const [isLoadingWord, setIsLoadingWord] = useState(!isEditing)
	const [isSaving, setIsSaving] = useState(false)
	const [wordRefresh, setWordRefresh] = useState(0)
	const [completedSetName, setCompletedSetName] = useState('')
	const [activeTool, setActiveTool] = useState('pencil')
	const [brushColor, setBrushColor] = useState('#2f241b')
	const [brushSize, setBrushSize] = useState(6)
	const [canUndo, setCanUndo] = useState(false)
	const canvasRef = useRef(null)
	const drawingRef = useRef(false)
	const undoStackRef = useRef([])
	const brushOptions = [
		{ id: 'pencil', label: 'Pencil', sizeMultiplier: 1, alpha: 1 },
		{ id: 'marker', label: 'Marker', sizeMultiplier: 2.5, alpha: 0.48 },
	]
	const drawingColors = [
		{ value: '#2f241b', label: 'Cocoa' },
		{ value: '#db7900', label: 'Mango' },
		{ value: '#d94f3d', label: 'Tomato' },
		{ value: '#3978b8', label: 'Blueberry' },
		{ value: '#578447', label: 'Leaf' },
		{ value: '#8a5bb5', label: 'Grape' },
		{ value: '#ef8ba8', label: 'Pink' },
	]

	// Shown under "Pictures picked for this word" as soon as the word appears.
	async function loadPicked(word, partOfSpeech) {
		try {
			const response = await fetch(`/api/images/word?${new URLSearchParams({ word, part_of_speech: partOfSpeech })}`, { credentials: 'same-origin' })
			const data = await response.json().catch(() => null)
			if (response.ok && Array.isArray(data?.images) && data.images.length) setPicked({ word, groups: Array.isArray(data.groups) && data.groups.length ? data.groups : [{ part: '', images: data.images }] })
		} catch {
			// The word can still be drawn; the search box below still works.
		}
	}

	useEffect(() => {
		// Editing a saved card: its word is already known, so no new word is fetched.
		if (isEditing) return undefined
		let cancelled = false

		getNextWord()
			.then((word) => {
				if (cancelled) return
				setCurrentWord(word)
				if (word) {
					loadPicked(word.word, word.part_of_speech)
					// The word itself is ready to search: one tap shows its hand-picked pictures.
					setSearch(word.word)
					setImages(null)
					setSearchedFor('')
				}
				if (!word) setSaveMessage('You have made flash cards for every available word.')
			})
			.catch((error) => {
				if (cancelled) return
				setCurrentWord(null)
				setWordError(error.message)
			})
			.finally(() => {
				if (!cancelled) setIsLoadingWord(false)
			})

		return () => {
			cancelled = true
		}
	}, [wordRefresh, isEditing])

	// Editing: load the card's word so the page shows the same meaning, suggested searches
	// and hand-picked pictures as when the card was made.
	const [editWord, setEditWord] = useState(null)
	useEffect(() => {
		if (!isEditing) return undefined
		let cancelled = false
		getFlashCard(cardId)
			.then((card) => {
				if (cancelled) return
				setEditWord(card)
				setSearch(card.word)
				loadPicked(card.word, card.part_of_speech)
			})
			.catch(() => {
				// The drawing can still be changed without the hints.
			})
		return () => { cancelled = true }
	}, [isEditing, cardId])

	// Put the saved drawing on the canvas once, so the learner can change it.
	const loadedCardRef = useRef(null)
	useEffect(() => {
		const canvas = canvasRef.current
		if (!editingCard || !canvas || loadedCardRef.current === editingCard.id) return
		loadedCardRef.current = editingCard.id
		if (!editingCard.drawing) return
		const image = new Image()
		image.onload = () => {
			const context = canvas.getContext('2d')
			context.clearRect(0, 0, canvas.width, canvas.height)
			context.drawImage(image, 0, 0, canvas.width, canvas.height)
		}
		image.src = editingCard.drawing
	}, [editingCard])

	async function saveChanges() {
		if (!editingCard || isSaving) return
		if (canvasIsBlank()) {
			setSaveMessage('Draw something before saving.')
			return
		}
		setIsSaving(true)
		setSaveMessage('')
		try {
			const updatedCard = await updateFlashCardDrawing({ id: editingCard.id, drawing: canvasRef.current.toDataURL() })
			onUpdateFlashCard?.(updatedCard)
			navigate('/home', { state: { editedCardName: updatedCard.name } })
		} catch (error) {
			setSaveMessage(error.message)
			setIsSaving(false)
		}
	}

	useEffect(() => {
		const dialog = setCompletedDialogRef.current
		if (!dialog) return
		if (completedSetName && !dialog.open) dialog.showModal()
		if (!completedSetName && dialog.open) dialog.close()
	}, [completedSetName])

	function closeSetCompletedDialog() {
		setCompletedSetName('')
	}

	function getCanvasPoint(event) {
		const canvas = canvasRef.current
		const bounds = canvas.getBoundingClientRect()

		return {
			x: ((event.clientX - bounds.left) / bounds.width) * canvas.width,
			y: ((event.clientY - bounds.top) / bounds.height) * canvas.height,
		}
	}

	function saveUndoState() {
		const canvas = canvasRef.current
		if (!canvas) return
		const context = canvas.getContext('2d')
		undoStackRef.current = [...undoStackRef.current, context.getImageData(0, 0, canvas.width, canvas.height)].slice(-10)
		setCanUndo(true)
	}

	function startDrawing(event) {
		const canvas = canvasRef.current
		const context = canvas.getContext('2d')
		const point = getCanvasPoint(event)
		const selectedBrush = brushOptions.find((brush) => brush.id === activeTool)

		saveUndoState()
		setSaveMessage((message) => message === 'Draw something before saving.' ? '' : message)
		drawingRef.current = true
		canvas.setPointerCapture(event.pointerId)
		context.beginPath()
		context.moveTo(point.x, point.y)
		context.strokeStyle = brushColor
		context.lineWidth = brushSize * (selectedBrush?.sizeMultiplier ?? 1)
		context.globalAlpha = selectedBrush?.alpha ?? 1
		context.globalCompositeOperation = activeTool === 'eraser' ? 'destination-out' : 'source-over'
		context.lineCap = 'round'
		context.lineJoin = 'round'
		context.lineTo(point.x + 0.01, point.y + 0.01)
		context.stroke()
	}

	function continueDrawing(event) {
		if (!drawingRef.current) return

		const point = getCanvasPoint(event)
		const context = canvasRef.current.getContext('2d')
		context.lineTo(point.x, point.y)
		context.stroke()
	}

	function stopDrawing() {
		drawingRef.current = false
		const context = canvasRef.current?.getContext('2d')
		if (context) {
			context.globalAlpha = 1
			context.globalCompositeOperation = 'source-over'
		}
	}

	function clearDrawing() {
		const canvas = canvasRef.current
		if (!canvas) return
		saveUndoState()
		canvas.getContext('2d').clearRect(0, 0, canvas.width, canvas.height)
	}

	function undoDrawing() {
		const canvas = canvasRef.current
		const previousState = undoStackRef.current.pop()
		if (!canvas || !previousState) return
		canvas.getContext('2d').putImageData(previousState, 0, 0)
		setCanUndo(undoStackRef.current.length > 0)
	}

	function resetDrawing() {
		const canvas = canvasRef.current
		if (!canvas) return
		canvas.getContext('2d').clearRect(0, 0, canvas.width, canvas.height)
		undoStackRef.current = []
		setCanUndo(false)
	}

	// True when nothing is drawn: never drawn on, cleared, erased away or undone to empty.
	function canvasIsBlank() {
		const canvas = canvasRef.current
		if (!canvas) return true
		const pixels = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data
		for (let alpha = 3; alpha < pixels.length; alpha += 4) {
			if (pixels[alpha] !== 0) return false
		}
		return true
	}

	async function saveFlashCard() {
		if (!currentWord || isSaving) {
			return
		}
		if (canvasIsBlank()) {
			setSaveMessage('Draw something before saving.')
			return
		}

		setIsSaving(true)
		try {
			const flashCard = await saveFlashCardRequest({
				wordId: currentWord.word_id,
				drawing: canvasRef.current.toDataURL(),
				setId: currentWord.set_id,
			})
			setIsLoadingWord(true)
			setWordError('')
			resetDrawing()
			onSaveFlashCard(flashCard)
			setSaveMessage(`saved:${flashCard.name}`)
			if (flashCard.setCompleted) setCompletedSetName(flashCard.setName)
			setWordRefresh((currentRefresh) => currentRefresh + 1)
		} catch (error) {
			setSaveMessage(error.message)
			if (error.status === 409) {
				setIsLoadingWord(true)
				setWordError('')
				setWordRefresh((currentRefresh) => currentRefresh + 1)
			}
		} finally {
			setIsSaving(false)
		}
	}
	const hints = useMemo(
		() => isEditing
			? editWord?.hints ?? []
			: !isLoadingWord && !wordError ? currentWord?.hints ?? [] : [],
		[isEditing, editWord, isLoadingWord, wordError, currentWord],
	)
	const shownWord = isEditing ? editWord : currentWord
	const showPartOfSpeech = hints.length > 1
	// The word's meaning and suggested searches stay in English (the Fluent Forever method);
	// a learner who chose Spanish or French can tap to see the meaning in that language too.
	const [nativeMeanings, setNativeMeanings] = useState({})
	async function showNativeMeaning(definition) {
		const key = `${language}:${definition}`
		if (nativeMeanings[key]) return
		// Hand-written translations first (src/data/definitionTranslations.js); the online
		// translator only for a meaning that is not listed there.
		const written = DEFINITION_TRANSLATIONS[definition]?.[language]
		if (written) {
			setNativeMeanings((current) => ({ ...current, [key]: written }))
			return
		}
		setNativeMeanings((current) => ({ ...current, [key]: '…' }))
		const text = await translateDefinition(definition, language)
		// The translator gives back the English text when it cannot be reached.
		setNativeMeanings((current) => ({
			...current,
			[key]: text && text !== definition ? text : t('The translation is not available right now.'),
		}))
	}

	const pickedGroups = picked && picked.word === shownWord?.word ? picked.groups : null
	// Search results show as one group; hand-picked pictures show one group per part of speech.
	// Nothing shows until the learner searches; picked pictures are what a search returns.
	const galleryGroups = searchGroups ?? (images ? [{ part: '', images }] : [])
	const saveStatusMessage = saveMessage.startsWith('saved:')
		? `“${saveMessage.slice('saved:'.length)}” ${t('was saved to your flash cards.')}`
		: t(wordError || saveMessage)
	// Label hand-picked groups by part of speech and meaning when a word has more than one.
	// Labels for a typed word's groups: part of speech, plus the meaning number when
	// the same part has more than one (for example "As an adjective, meaning 2").
	function groupLabel(group) {
		if (!group.part) return ''
		const sameParts = galleryGroups.filter((item) => item.part === group.part).length
		const parts = new Set(galleryGroups.map((item) => item.part)).size
		const label = parts > 1 || sameParts > 1
			? t(`As ${group.part === 'adjective' ? 'an' : 'a'} ${group.part}`)
			: ''
		return sameParts > 1 ? `${label}, ${t('meaning')} ${(group.sense ?? 0) + 1}` : label
	}

	return (
		<main className="draw-page">
			<section aria-label="Draw and explore images" className="draw-workspace">
				<div className="drawing-column">
					<div className="drawing-column-heading">
						<label className="draw-word-label">{isEditing ? t('Change your drawing for') : t('Draw this word')}</label>
						{currentWord?.set_name && (
							<p className="draw-set-progress">
								{currentWord.set_name} · {t('Card')} {currentWord.set_card_number} {t('of')} {currentWord.set_card_limit}
							</p>
						)}
					</div>
					
					<label className="draw-word">
						{isEditing
							? editingCard?.name ?? t('This flash card could not be found.')
							: isLoadingWord
								? t('Loading a word...')
								: wordError
									? t('Word unavailable')
									: currentWord?.word ?? t('All words completed')}
					</label>
					{hints.length > 0 && (
						<div className="word-hint">
							{hints.map((hint) => (
								<div className="word-hint-entry" key={hint.partOfSpeech}>
									{showPartOfSpeech && (
										<p className="word-hint-part">{t(`As ${hint.partOfSpeech === 'adjective' ? 'an' : 'a'} ${hint.partOfSpeech}:`)}</p>
									)}
									{hint.senses.map((sense, index) => (
										<div className="word-hint-sense" key={sense.searchPhrase}>
											<p>
												<strong>{hint.senses.length > 1 ? `${t('Meaning')} ${index + 1}:` : `${t('Meaning')}:`}</strong> <span lang="en">{sense.definition}</span>
											</p>
											{language !== 'en' && (nativeMeanings[`${language}:${sense.definition}`]
												? <p className="word-hint-native" lang={language}>{nativeMeanings[`${language}:${sense.definition}`]}</p>
												: (
													<button className="use-hint-button native-meaning-button" onClick={() => showNativeMeaning(sense.definition)} type="button">
														{t('Show the meaning in my language')}
													</button>
												))}
											<p>
												{t(sense.moreSearches?.length ? 'Suggested picture searches:' : 'Suggested picture search:')}{' '}
												<strong lang="en">{[sense.searchPhrase, ...(sense.moreSearches ?? [])].join(' · ')}</strong>
											</p>
											<button
												className="use-hint-button"
												type="button"
												onClick={() => searchSuggestion({ partOfSpeech: hint.partOfSpeech, sense: index, searchPhrase: sense.searchPhrase })}
												disabled={isSearching}
											>
												{t('Search for this')}
											</button>
										</div>
									))}
								</div>
							))}
						</div>
					)}
					<div className="drawing-toolbar">
						<p>{t('Use your mouse or finger to draw')}</p>
						<div className="drawing-actions">
							<button className="clear-drawing-button" disabled={!canUndo} onClick={undoDrawing} type="button">
								{t('Undo')}
							</button>
							<button className="clear-drawing-button" onClick={clearDrawing} type="button">
								{t('Clear')}
							</button>
							{isEditing ? (
								<>
									<button className="clear-drawing-button" onClick={() => navigate('/home')} type="button">
										{t('Cancel')}
									</button>
									<button
										className="save-flashcard-button"
										disabled={!editingCard || isSaving}
										onClick={saveChanges}
										type="button"
									>
										{isSaving ? t('Saving...') : t('Save changes')}
									</button>
								</>
							) : (
								<button
									className="save-flashcard-button"
									disabled={!currentWord || isLoadingWord || isSaving}
									onClick={saveFlashCard}
									type="button"
								>
									{isSaving ? t('Saving...') : t('Save flash card')}
								</button>
							)}
						</div>
					</div>
					<div aria-label="Drawing tools" className="drawing-controls">
						<div className="drawing-control-group">
							<span className="drawing-control-label" id="drawing-tool-label">{t('Tool')}</span>
							<div aria-labelledby="drawing-tool-label" className="drawing-tool-options" role="group">
								{brushOptions.map((brush) => (
									<button
										aria-pressed={activeTool === brush.id}
										className={`drawing-tool-button${activeTool === brush.id ? ' is-active' : ''}`}
										key={brush.id}
										onClick={() => setActiveTool(brush.id)}
										type="button"
									>
										{t(brush.label)}
									</button>
								))}
								<button
									aria-pressed={activeTool === 'eraser'}
									className={`drawing-tool-button${activeTool === 'eraser' ? ' is-active' : ''}`}
									onClick={() => setActiveTool('eraser')}
									type="button"
								>
									{t('Eraser')}
								</button>
							</div>
						</div>
						<div className="drawing-control-group">
							<span className="drawing-control-label" id="drawing-color-label">{t('Color')}</span>
							<div aria-labelledby="drawing-color-label" className="drawing-color-options" role="group">
								{drawingColors.map((color) => (
									<button
										aria-label={`${t(color.label)} ${t('color')}`}
										aria-pressed={brushColor === color.value}
										className={`drawing-color-button${brushColor === color.value ? ' is-active' : ''}`}
										key={color.value}
										onClick={() => {
											setBrushColor(color.value)
											if (activeTool === 'eraser') setActiveTool('pencil')
										}}
										style={{ '--swatch-color': color.value }}
										type="button"
									/>
								))}
							</div>
						</div>
						<div className="drawing-control-group drawing-size-control">
							<label className="drawing-control-label" htmlFor="drawing-size">{t('Brush size')}: {brushSize}</label>
							<input
								id="drawing-size"
								max="20"
								min="2"
								onChange={(event) => setBrushSize(Number(event.target.value))}
								type="range"
								value={brushSize}
							/>
						</div>
					</div>
					<p className="flashcard-save-message" aria-live="polite" role="status">
						{saveStatusMessage}
					</p>
					<div className="drawing-canvas-wrap">
						<canvas
							className="drawing-canvas"
							height="560"
							onPointerCancel={stopDrawing}
							onPointerDown={startDrawing}
							onPointerMove={continueDrawing}
							onPointerUp={stopDrawing}
							ref={canvasRef}
							style={{ cursor: getDrawingCursor(activeTool, brushSize) }}
							width="800"
						/>
						<span aria-hidden="true" className="canvas-hint"></span>
					</div>
					<dialog
						aria-labelledby="set-completed-title"
						className="set-completed-dialog"
						onClose={closeSetCompletedDialog}
						ref={setCompletedDialogRef}
					>
						<div className="set-completed-content">
							<span aria-hidden="true" className="set-completed-icon">🎉</span>
							<p className="draw-eyebrow">{t('Achievement unlocked')}</p>
							<h2 id="set-completed-title">{t('Set complete!')}</h2>
							<p>{t('You finished all 10 cards in')} <strong>{completedSetName}</strong>. {t('Great work!')}</p>
							<button className="save-flashcard-button" onClick={closeSetCompletedDialog} type="button">{t('Keep going')}</button>
						</div>
					</dialog>
				</div>

				<aside aria-labelledby="reference-title" className="reference-column">
					<div className="reference-heading">
						<p className="draw-eyebrow">{t('Get inspired')}</p>
						<h1 id="reference-title">{t('Picture search')}</h1>
					</div>
					<form className="image-search" onSubmit={searchPictures}>
						<FaSearch className="image-search-icon" aria-hidden="true" />
						<input
							id="image-search-input"
							aria-label={t('Search reference pictures')}
							maxLength={80}
							onChange={(event) => setSearch(event.target.value)}
							placeholder={t('Search pictures...')}
							type="search"
							value={search}
						/>
						<button className="picture-search-button" type="submit" disabled={isSearching || !search.trim()}>
							{isSearching ? t('Searching…') : t('Search')}
						</button>
					</form>
					{searchedFor && (
						<p className="picture-search-status">
							{t(searchWasCorrected ? 'Showing pictures for:' : 'Searching in English for:')} <strong lang="en">{searchedFor}</strong>
						</p>
					)}
					<p className="picture-search-status" role="status">
						{isSearching ? t('Looking for reference pictures…') : t(searchMessage) ||
							(images?.length === 0 ? t('No pictures found. Try a related word, such as clock for time.') : '')}
					</p>
					{resultsArePicked && images && (
						<p className="picked-title">{t('Pictures picked for this word')}</p>
					)}
					{galleryGroups.map((group) => (
						<div key={`${group.part}-${group.sense ?? 0}`}>
							{groupLabel(group) && <p className="picked-part">{groupLabel(group)}</p>}
							<div className="reference-gallery" aria-busy={isSearching}>
								{group.images.map((image) => (
									<figure className="reference-picture" key={image.id}>
										<button
											aria-label={`${t('Enlarge picture:')} ${image.description}`}
											className="reference-thumb-button"
											onClick={() => setEnlargedImage(image)}
											type="button"
										>
											<img src={image.thumbnail} alt="" loading="lazy" />
										</button>
									</figure>
								))}
							</div>
						</div>
					))}
					<p className="picture-search-credit">{t('Pictures from Pixabay. Tap a picture to see it larger.')}</p>
					<dialog
						aria-labelledby="enlarged-picture-title"
						className="enlarged-picture-dialog"
						onCancel={closeEnlargedImage}
						onClick={closeOnBackdropClick}
						onClose={closeEnlargedImage}
						ref={enlargeDialogRef}
					>
						{enlargedImage && (
							<div className="enlarged-picture-content">
								<div className="enlarged-picture-header">
									<h2 id="enlarged-picture-title">{t('Reference picture')}</h2>
									<button className="enlarged-picture-close" type="button" onClick={closeEnlargedImage} autoFocus>
										{t('Close')}
									</button>
								</div>
								<img src={enlargedImage.thumbnail} alt={enlargedCaption} />
								<p className="enlarged-picture-description">{enlargedCaption}</p>
								<p className="enlarged-picture-credit">{t('Pictures from Pixabay.')}</p>
							</div>
						)}
					</dialog>
				</aside>
			</section>
		</main>
	)
}

export default DrawPage
