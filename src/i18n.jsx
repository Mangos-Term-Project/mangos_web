/* eslint-disable react-refresh/only-export-components */
import { createContext, useContext, useEffect, useMemo, useState } from 'react'

const LANGUAGE_KEY = 'mangos-language'

const translations = {
  es: {
    Language: 'Idioma',
    English: 'Inglés', Spanish: 'Español', French: 'Francés',
    'A little practice. A lot of progress.': 'Un poco de práctica. Mucho progreso.',
    'English Learning': 'Aprendizaje de inglés',
    'Grow your confidence, one picture at a time.': 'Gana confianza, una imagen a la vez.',
    'Start learning': 'Empezar a aprender',
    'Your learning garden': 'Tu jardín de aprendizaje', 'Ready to grow?': '¿Listo para crecer?',
    'Build your vocabulary': 'Amplía tu vocabulario', 'Create your': 'Crea tus', 'Flash Cards': 'tarjetas de memoria',
    'Put your knowledge to work': 'Pon en práctica lo que sabes', 'Quiz yourself': 'Ponte a prueba',
    'Choose a set': 'Elige un conjunto', 'Make a set of 50 cards': 'Crea un conjunto de 50 tarjetas',
    'Keep growing': 'Sigue creciendo', 'Review your flash cards': 'Repasa tus tarjetas de memoria',
    "You haven't saved any flash cards yet.": 'Todavía no has guardado ninguna tarjeta.',
    'Create your first one': 'Crea la primera', 'Reviewing your set': 'Repasando tu conjunto',
    'Tap to see the word': 'Toca para ver la palabra', 'Tap to reveal the drawing': 'Toca para revelar el dibujo',
    'No drawing saved': 'No hay ningún dibujo guardado', 'Previous': 'Anterior', 'Next': 'Siguiente',
    'This set doesn\'t have any flash cards yet.': 'Este conjunto todavía no tiene tarjetas.',
    'Ready to practice?': '¿Listo para practicar?', 'Choose a set to quiz': 'Elige un conjunto para el cuestionario',
    'No sets are ready to quiz yet. Keep creating flash cards—your set will be ready after 50 cards.': 'Todavía no hay conjuntos listos para practicar. Sigue creando tarjetas: el conjunto estará listo al llegar a 50.',
    'Set complete': 'Conjunto terminado', 'Nice work!': '¡Buen trabajo!',
    'Back to your sets': 'Volver a tus conjuntos', 'Which drawing matches this word?': '¿Qué dibujo corresponde a esta palabra?',
    'Drawing choices': 'Opciones de dibujo', 'Choose the drawing that matches the word.': 'Elige el dibujo que corresponde a la palabra.',
    'That’s right!': '¡Correcto!', 'Not quite—the answer is': 'No exactamente: la respuesta es',
    'Finish quiz': 'Terminar cuestionario', 'Next question': 'Siguiente pregunta', 'Check answer': 'Comprobar respuesta',
    'This set doesn’t have any cards to quiz yet.': 'Este conjunto todavía no tiene tarjetas para el cuestionario.',
    'Your house': 'Tu casa', 'item': 'artículo', 'items': 'artículos', 'Image coming soon': 'Imagen próximamente',
    'Your house is waiting for its first item.': 'Tu casa espera su primer artículo.', 'Browse the store': 'Visitar la tienda',
    'The Store': 'La tienda', 'You have': 'Tienes', 'coins': 'monedas', 'was added to your house.': 'se añadió a tu casa.',
    'Could not complete the purchase.': 'No se pudo completar la compra.', 'In your house': 'En tu casa', 'Buying…': 'Comprando…',
    'Need more coins': 'Necesitas más monedas', Buy: 'Comprar',
    'Welcome back': 'Qué bueno verte de nuevo', 'Log in to Mangos': 'Inicia sesión en Mangos',
    'Pick up where your English practice left off.': 'Continúa donde dejaste tu práctica de inglés.',
    Username: 'Nombre de usuario', Password: 'Contraseña', 'Your username': 'Tu nombre de usuario', 'Your password': 'Tu contraseña',
    'Logging in...': 'Iniciando sesión...', 'Log in': 'Iniciar sesión',
    'Start your learning journey': 'Comienza tu aprendizaje', 'Create an account': 'Crear una cuenta',
    'Set up your Mangos learner profile.': 'Configura tu perfil de estudiante de Mangos.', 'Your name': 'Tu nombre',
    'Create a username': 'Crea un nombre de usuario', 'Choose a username': 'Elige un nombre de usuario',
    'Create a password': 'Crea una contraseña', 'Choose a password': 'Elige una contraseña',
    'Confirm your password': 'Confirma tu contraseña', 'Enter your password again': 'Escribe tu contraseña otra vez',
    'Creating account...': 'Creando cuenta...', 'Already have an account?': '¿Ya tienes una cuenta?',
    'Sign out': 'Cerrar sesión', House: 'Casa', Store: 'Tienda',
    'Draw this word': 'Dibuja esta palabra', 'Loading a word...': 'Cargando una palabra...', 'Word unavailable': 'Palabra no disponible',
    'All words completed': 'Has completado todas las palabras', 'Suggested picture searches:': 'Búsquedas de imágenes sugeridas:',
    'Suggested picture search:': 'Búsqueda de imágenes sugerida:', 'Search for this': 'Buscar esto',
    'Use your mouse or finger to draw': 'Usa el ratón o el dedo para dibujar', Undo: 'Deshacer', Clear: 'Borrar',
    'Draw something before saving.': 'Dibuja algo antes de guardar.',
    'Edit drawing': 'Editar dibujo', 'Change your drawing for': 'Cambia tu dibujo de', 'Save changes': 'Guardar cambios', Cancel: 'Cancelar',
    'Your new drawing was saved for': 'Se guardó tu nuevo dibujo de', 'This flash card could not be found.': 'No se encontró esta tarjeta.',
    'That flash card could not be found.': 'No se encontró esa tarjeta.',
    'Save flash card': 'Guardar tarjeta', 'Saving...': 'Guardando...', Tool: 'Herramienta', Color: 'Color',
    Pencil: 'Lápiz', Marker: 'Rotulador', Eraser: 'Borrador', 'Brush size': 'Tamaño del pincel',
    'Achievement unlocked': 'Logro desbloqueado', 'Set complete!': '¡Conjunto terminado!',
    'You finished all 50 cards in': 'Terminaste las 50 tarjetas de', 'Great work!': '¡Excelente trabajo!', 'Keep going': 'Continuar',
    'Get inspired': 'Inspírate', 'Picture search': 'Búsqueda de imágenes', 'Search pictures...': 'Buscar imágenes...',
    'Searching…': 'Buscando…', Search: 'Buscar', 'Looking for reference pictures…': 'Buscando imágenes de referencia…',
    'No pictures found. Try a related word, such as clock for time.': 'No se encontraron imágenes. Prueba con una palabra relacionada.',
    'Please try a different word.': 'Por favor, prueba con otra palabra.',
    'Pictures are only for our vocabulary words. Try one, such as dog or house.': 'Las imágenes son solo para nuestras palabras de vocabulario. Prueba con una, como perro o casa.',
    'Enlarge picture:': 'Ampliar imagen:',
    'Please wait a minute before searching again.': 'Espera un minuto antes de volver a buscar.',
    'Picture search is not configured yet.': 'La búsqueda de imágenes todavía no está configurada.',
    'Enter a word to search.': 'Escribe una palabra para buscar.',
    'Picture search is unavailable. Please try again.': 'La búsqueda de imágenes no está disponible. Inténtalo de nuevo.',
    'Could not load pictures.': 'No se pudieron cargar las imágenes.',
    'Could not reach the picture provider. Please try again.': 'No se pudo conectar con el servicio de imágenes. Inténtalo de nuevo.',
    'Pictures picked for this word': 'Imágenes seleccionadas para esta palabra',
    'Searching in English for:': 'Buscando en inglés:',
    'Showing pictures for:': 'Mostrando imágenes de:',
    'Pictures from Pixabay. Tap a picture to see it larger.': 'Imágenes de Pixabay. Toca una imagen para verla más grande.',
    'Reference picture': 'Imagen de referencia', Close: 'Cerrar', 'Pictures from Pixabay.': 'Imágenes de Pixabay.',
    'As a noun:': 'Como sustantivo:', 'As an adjective:': 'Como adjetivo:', 'As a verb:': 'Como verbo:',
    'As an adjective': 'Como adjetivo', 'As a noun': 'Como sustantivo', 'As a verb': 'Como verbo',
    Meaning: 'Significado', 'Search reference pictures': 'Buscar imágenes de referencia',
    'card': 'tarjeta', 'cards': 'tarjetas', 'In review': 'En repaso',
    Card: 'Tarjeta', of: 'de', Quiz: 'Cuestionario',
    'Show the word': 'Mostrar la palabra', 'Reveal drawing for': 'Revelar el dibujo de',
    'House of': 'Casa de', 'You got': 'Obtuviste', 'out of': 'de', 'correct in': 'correctas en',
    'coin earned!': 'moneda ganada!', 'You already earned a coin for this card.': 'Ya ganaste una moneda por esta tarjeta.',
    'Could not award your quiz coin.': 'No se pudo otorgar la moneda del cuestionario.',
    Question: 'Pregunta', meaning: 'significado', color: 'color', Cocoa: 'Cacao', Mango: 'Mango',
    Tomato: 'Tomate', Blueberry: 'Arándano', Leaf: 'Hoja', Grape: 'Uva', Pink: 'Rosa',
    'You have made flash cards for every available word.': 'Ya has creado tarjetas con todas las palabras disponibles.',
    'was saved to your flash cards.': 'se guardó en tus tarjetas.',
    'Please enter your name.': 'Escribe tu nombre.', 'Name must be 256 characters or fewer.': 'El nombre debe tener 256 caracteres o menos.',
    'Username must be 3 to 30 characters: letters, numbers or underscores.': 'El nombre de usuario debe tener entre 3 y 30 caracteres: letras, números o guiones bajos.',
    'Password must be at least 8 characters.': 'La contraseña debe tener al menos 8 caracteres.',
    'Password must be at most 72 characters.': 'La contraseña debe tener como máximo 72 caracteres.',
    'Passwords do not match.': 'Las contraseñas no coinciden.',
    // Email verification
    'Email address': 'Correo electrónico',
    "Yours, or a parent's, guardian's or teacher's. We will send a 6-digit code to it.": 'El tuyo o el de tu madre, padre, tutor o maestro. Le enviaremos un código de 6 dígitos.',
    'One more step': 'Un paso más', 'Check your email': 'Revisa tu correo', 'Loading...': 'Cargando...',
    'We sent a 6-digit code to': 'Enviamos un código de 6 dígitos a',
    "If you used a parent's, guardian's or teacher's email, ask them for the code.": 'Si usaste el correo de tu madre, padre, tutor o maestro, pídele el código.',
    'Verification code': 'Código de verificación', 'Checking...': 'Comprobando...', Verify: 'Verificar',
    'Send a new code': 'Enviar un código nuevo', 'Use a different email': 'Usar otro correo',
    'You can ask for a new code in': 'Puedes pedir un código nuevo en', seconds: 'segundos',
    'Add your email': 'Añade tu correo', 'Add an email address to start using Mangos.': 'Añade un correo electrónico para empezar a usar Mangos.',
    'Sending...': 'Enviando...', 'Send code': 'Enviar código', 'A new code is on its way.': 'Un código nuevo está en camino.',
    'Please enter a valid email address.': 'Escribe un correo electrónico válido.',
    'Please verify your email to continue.': 'Verifica tu correo para continuar.',
    'Please wait a minute before asking for another code.': 'Espera un minuto antes de pedir otro código.',
    'Too many codes this hour. Please try again later.': 'Demasiados códigos en esta hora. Inténtalo más tarde.',
    'We could not send the email. Please try again later.': 'No pudimos enviar el correo. Inténtalo más tarde.',
    'Enter the 6-digit code from the email.': 'Escribe el código de 6 dígitos del correo.',
    'There is no active code. Ask for a new one.': 'No hay ningún código activo. Pide uno nuevo.',
    'That code has expired. Ask for a new one.': 'Ese código ha caducado. Pide uno nuevo.',
    'Too many wrong tries. Ask for a new code.': 'Demasiados intentos fallidos. Pide un código nuevo.',
    'That code is not right. 4 tries left.': 'Ese código no es correcto. Te quedan 4 intentos.',
    'That code is not right. 3 tries left.': 'Ese código no es correcto. Te quedan 3 intentos.',
    'That code is not right. 2 tries left.': 'Ese código no es correcto. Te quedan 2 intentos.',
    'That code is not right. 1 try left.': 'Ese código no es correcto. Te queda 1 intento.',
    'Email verification is turned off on this server.': 'La verificación por correo está desactivada en este servidor.',
    'Email sending is not set up on this server yet.': 'El envío de correos todavía no está configurado en este servidor.',
    "Make a set of 10 cards": "Crea un conjunto de 10 tarjetas",
    "No sets are ready to quiz yet. Keep creating flash cards—your set will be ready after 10 cards.": "Todavía no hay conjuntos listos para practicar. Sigue creando tarjetas: el conjunto estará listo al llegar a 10.",
    "You finished all 10 cards in": "Terminaste las 10 tarjetas de",
    "Account": "Cuenta",
    "Your account": "Tu cuenta",
    "Change your password or delete your account.": "Cambia tu contraseña o elimina tu cuenta.",
    "Change password": "Cambiar contraseña",
    "Current password": "Contraseña actual",
    "New password": "Contraseña nueva",
    "Type the new password again": "Escribe la contraseña nueva otra vez",
    "The new passwords do not match.": "Las contraseñas nuevas no coinciden.",
    "Your password was changed. Other devices were signed out.": "Tu contraseña se cambió. Se cerró la sesión en los demás dispositivos.",
    "Delete account": "Eliminar cuenta",
    "This deletes your account, flash cards, drawings, coins and pets for good. It cannot be undone.": "Esto elimina para siempre tu cuenta, tus tarjetas, tus dibujos, tus monedas y tus mascotas. No se puede deshacer.",
    "Type your username to confirm": "Escribe tu nombre de usuario para confirmar",
    "Deleting...": "Eliminando...",
    "Delete my account": "Eliminar mi cuenta",
    "Your current password is not correct.": "Tu contraseña actual no es correcta.",
    "Too many wrong passwords. Please try again in 15 minutes.": "Demasiadas contraseñas incorrectas. Inténtalo de nuevo en 15 minutos.",
    "Choose a new password that is different from the current one.": "Elige una contraseña nueva distinta de la actual.",
    "coin for reviewing!": "moneda por repasar!",
    "Show the meaning in my language": "Ver el significado en mi idioma",
    "The translation is not available right now.": "La traducción no está disponible en este momento.",
  },
  fr: {
    Language: 'Langue',
    English: 'Anglais', Spanish: 'Espagnol', French: 'Français',
    'A little practice. A lot of progress.': 'Un peu de pratique. Beaucoup de progrès.',
    'English Learning': 'Apprentissage de l’anglais',
    'Grow your confidence, one picture at a time.': 'Gagnez en confiance, une image à la fois.',
    'Start learning': 'Commencer à apprendre',
    'Your learning garden': 'Votre jardin d’apprentissage', 'Ready to grow?': 'Prêt à progresser ?',
    'Build your vocabulary': 'Enrichissez votre vocabulaire', 'Create your': 'Créez vos', 'Flash Cards': 'cartes mémoire',
    'Put your knowledge to work': 'Mettez vos connaissances en pratique', 'Quiz yourself': 'Testez-vous',
    'Choose a set': 'Choisir une série', 'Make a set of 50 cards': 'Créer une série de 50 cartes',
    'Keep growing': 'Continuez à progresser', 'Review your flash cards': 'Réviser vos cartes mémoire',
    "You haven't saved any flash cards yet.": 'Vous n’avez pas encore enregistré de cartes mémoire.',
    'Create your first one': 'Créez la première', 'Reviewing your set': 'Révision de votre série',
    'Tap to see the word': 'Touchez pour voir le mot', 'Tap to reveal the drawing': 'Touchez pour révéler le dessin',
    'No drawing saved': 'Aucun dessin enregistré', Previous: 'Précédent', Next: 'Suivant',
    'This set doesn\'t have any flash cards yet.': 'Cette série ne contient pas encore de cartes mémoire.',
    'Ready to practice?': 'Prêt à vous entraîner ?', 'Choose a set to quiz': 'Choisissez une série pour le quiz',
    'No sets are ready to quiz yet. Keep creating flash cards—your set will be ready after 50 cards.': 'Aucune série n’est encore prête. Continuez à créer des cartes : la série sera prête après 50 cartes.',
    'Set complete': 'Série terminée', 'Nice work!': 'Beau travail !', 'Back to your sets': 'Retour à vos séries',
    'Which drawing matches this word?': 'Quel dessin correspond à ce mot ?', 'Drawing choices': 'Choix de dessins',
    'Choose the drawing that matches the word.': 'Choisissez le dessin qui correspond au mot.', 'That’s right!': 'C’est exact !',
    'Not quite—the answer is': 'Pas tout à fait : la réponse est', 'Finish quiz': 'Terminer le quiz',
    'Next question': 'Question suivante', 'Check answer': 'Vérifier la réponse',
    'This set doesn’t have any cards to quiz yet.': 'Cette série ne contient pas encore de cartes à tester.',
    'Your house': 'Votre maison', item: 'objet', items: 'objets', 'Image coming soon': 'Image à venir',
    'Your house is waiting for its first item.': 'Votre maison attend son premier objet.', 'Browse the store': 'Visiter la boutique',
    'The Store': 'La boutique', 'You have': 'Vous avez', coins: 'pièces', 'was added to your house.': 'a été ajouté à votre maison.',
    'Could not complete the purchase.': 'L’achat n’a pas pu être effectué.', 'In your house': 'Dans votre maison', 'Buying…': 'Achat…',
    'Need more coins': 'Pas assez de pièces', Buy: 'Acheter', 'Welcome back': 'Bon retour',
    'Log in to Mangos': 'Se connecter à Mangos', 'Pick up where your English practice left off.': 'Reprenez votre apprentissage de l’anglais là où vous l’aviez laissé.',
    Username: 'Nom d’utilisateur', Password: 'Mot de passe', 'Your username': 'Votre nom d’utilisateur', 'Your password': 'Votre mot de passe',
    'Logging in...': 'Connexion...', 'Log in': 'Se connecter', 'Start your learning journey': 'Commencez votre apprentissage',
    'Create an account': 'Créer un compte', 'Set up your Mangos learner profile.': 'Configurez votre profil d’apprenant Mangos.',
    'Your name': 'Votre nom', 'Create a username': 'Créer un nom d’utilisateur', 'Choose a username': 'Choisissez un nom d’utilisateur',
    'Create a password': 'Créer un mot de passe', 'Choose a password': 'Choisissez un mot de passe',
    'Confirm your password': 'Confirmez votre mot de passe', 'Enter your password again': 'Saisissez à nouveau votre mot de passe',
    'Creating account...': 'Création du compte...', 'Already have an account?': 'Vous avez déjà un compte ?',
    'Sign out': 'Se déconnecter', House: 'Maison', Store: 'Boutique',
    'Draw this word': 'Dessinez ce mot', 'Loading a word...': 'Chargement d’un mot...', 'Word unavailable': 'Mot indisponible',
    'All words completed': 'Tous les mots sont terminés', 'Suggested picture searches:': 'Recherches d’images suggérées :',
    'Suggested picture search:': 'Recherche d’image suggérée :', 'Search for this': 'Rechercher ceci',
    'Use your mouse or finger to draw': 'Dessinez avec votre souris ou votre doigt', Undo: 'Annuler', Clear: 'Effacer',
    'Draw something before saving.': 'Dessinez quelque chose avant d’enregistrer.',
    'Edit drawing': 'Modifier le dessin', 'Change your drawing for': 'Modifiez votre dessin pour', 'Save changes': 'Enregistrer les modifications', Cancel: 'Annuler',
    'Your new drawing was saved for': 'Votre nouveau dessin a été enregistré pour', 'This flash card could not be found.': 'Cette carte mémoire est introuvable.',
    'That flash card could not be found.': 'Cette carte mémoire est introuvable.',
    'Save flash card': 'Enregistrer la carte mémoire', 'Saving...': 'Enregistrement...', Tool: 'Outil', Color: 'Couleur',
    Pencil: 'Crayon', Marker: 'Feutre', Eraser: 'Gomme', 'Brush size': 'Taille du pinceau',
    'Achievement unlocked': 'Succès débloqué', 'Set complete!': 'Série terminée !',
    'You finished all 50 cards in': 'Vous avez terminé les 50 cartes de', 'Great work!': 'Excellent travail !', 'Keep going': 'Continuer',
    'Get inspired': 'Trouvez l’inspiration', 'Picture search': 'Recherche d’images', 'Search pictures...': 'Rechercher des images...',
    'Searching…': 'Recherche…', Search: 'Rechercher', 'Looking for reference pictures…': 'Recherche d’images de référence…',
    'No pictures found. Try a related word, such as clock for time.': 'Aucune image trouvée. Essayez un mot associé.',
    'Please try a different word.': 'Essayez un autre mot, s’il vous plaît.',
    'Pictures are only for our vocabulary words. Try one, such as dog or house.': 'Les images sont seulement pour nos mots de vocabulaire. Essayez-en un, comme chien ou maison.',
    'Enlarge picture:': 'Agrandir l’image :',
    'Please wait a minute before searching again.': 'Attendez une minute avant de chercher à nouveau.',
    'Picture search is not configured yet.': 'La recherche d’images n’est pas encore configurée.',
    'Enter a word to search.': 'Écrivez un mot à chercher.',
    'Picture search is unavailable. Please try again.': 'La recherche d’images n’est pas disponible. Réessayez.',
    'Could not load pictures.': 'Impossible de charger les images.',
    'Could not reach the picture provider. Please try again.': 'Impossible de joindre le service d’images. Réessayez.',
    'Pictures picked for this word': 'Images sélectionnées pour ce mot',
    'Searching in English for:': 'Recherche en anglais :',
    'Showing pictures for:': 'Images pour :',
    'Pictures from Pixabay. Tap a picture to see it larger.': 'Images de Pixabay. Touchez une image pour l’agrandir.',
    'Reference picture': 'Image de référence', Close: 'Fermer', 'Pictures from Pixabay.': 'Images de Pixabay.',
    'As a noun:': 'Comme nom :', 'As an adjective:': 'Comme adjectif :', 'As a verb:': 'Comme verbe :',
    'As an adjective': 'Comme adjectif', 'As a noun': 'Comme nom', 'As a verb': 'Comme verbe',
    Meaning: 'Sens', 'Search reference pictures': 'Rechercher des images de référence',
    card: 'carte', cards: 'cartes', 'In review': 'À réviser',
    Card: 'Carte', of: 'sur', Quiz: 'Quiz',
    'Show the word': 'Afficher le mot', 'Reveal drawing for': 'Révéler le dessin de',
    'House of': 'Maison de', 'You got': 'Vous avez obtenu', 'out of': 'sur', 'correct in': 'bonnes réponses dans',
    'coin earned!': 'pièce gagnée !', 'You already earned a coin for this card.': 'Vous avez déjà gagné une pièce pour cette carte.',
    'Could not award your quiz coin.': 'Impossible d’attribuer la pièce du quiz.',
    Question: 'Question', meaning: 'sens', color: 'couleur', Cocoa: 'Cacao', Mango: 'Mangue',
    Tomato: 'Tomate', Blueberry: 'Myrtille', Leaf: 'Feuille', Grape: 'Raisin', Pink: 'Rose',
    'You have made flash cards for every available word.': 'Vous avez créé des cartes mémoire pour tous les mots disponibles.',
    'was saved to your flash cards.': 'a été enregistré dans vos cartes mémoire.',
    'Please enter your name.': 'Veuillez saisir votre nom.', 'Name must be 256 characters or fewer.': 'Le nom doit comporter 256 caractères ou moins.',
    'Username must be 3 to 30 characters: letters, numbers or underscores.': 'Le nom d’utilisateur doit comporter de 3 à 30 caractères : lettres, chiffres ou traits de soulignement.',
    'Password must be at least 8 characters.': 'Le mot de passe doit comporter au moins 8 caractères.',
    'Password must be at most 72 characters.': 'Le mot de passe doit comporter au maximum 72 caractères.',
    'Passwords do not match.': 'Les mots de passe ne correspondent pas.',
    // Email verification
    'Email address': 'Adresse e-mail',
    "Yours, or a parent's, guardian's or teacher's. We will send a 6-digit code to it.": 'La vôtre, ou celle d’un parent, d’un tuteur ou d’un enseignant. Nous y enverrons un code à 6 chiffres.',
    'One more step': 'Encore une étape', 'Check your email': 'Vérifiez vos e-mails', 'Loading...': 'Chargement...',
    'We sent a 6-digit code to': 'Nous avons envoyé un code à 6 chiffres à',
    "If you used a parent's, guardian's or teacher's email, ask them for the code.": 'Si vous avez utilisé l’e-mail d’un parent, d’un tuteur ou d’un enseignant, demandez-lui le code.',
    'Verification code': 'Code de vérification', 'Checking...': 'Vérification...', Verify: 'Vérifier',
    'Send a new code': 'Envoyer un nouveau code', 'Use a different email': 'Utiliser une autre adresse',
    'You can ask for a new code in': 'Vous pourrez demander un nouveau code dans', seconds: 'secondes',
    'Add your email': 'Ajoutez votre e-mail', 'Add an email address to start using Mangos.': 'Ajoutez une adresse e-mail pour commencer à utiliser Mangos.',
    'Sending...': 'Envoi...', 'Send code': 'Envoyer le code', 'A new code is on its way.': 'Un nouveau code est en route.',
    'Please enter a valid email address.': 'Veuillez saisir une adresse e-mail valide.',
    'Please verify your email to continue.': 'Veuillez vérifier votre adresse e-mail pour continuer.',
    'Please wait a minute before asking for another code.': 'Attendez une minute avant de demander un autre code.',
    'Too many codes this hour. Please try again later.': 'Trop de codes demandés cette heure-ci. Réessayez plus tard.',
    'We could not send the email. Please try again later.': 'Nous n’avons pas pu envoyer l’e-mail. Réessayez plus tard.',
    'Enter the 6-digit code from the email.': 'Saisissez le code à 6 chiffres reçu par e-mail.',
    'There is no active code. Ask for a new one.': 'Aucun code actif. Demandez-en un nouveau.',
    'That code has expired. Ask for a new one.': 'Ce code a expiré. Demandez-en un nouveau.',
    'Too many wrong tries. Ask for a new code.': 'Trop d’essais incorrects. Demandez un nouveau code.',
    'That code is not right. 4 tries left.': 'Ce code n’est pas correct. Il reste 4 essais.',
    'That code is not right. 3 tries left.': 'Ce code n’est pas correct. Il reste 3 essais.',
    'That code is not right. 2 tries left.': 'Ce code n’est pas correct. Il reste 2 essais.',
    'That code is not right. 1 try left.': 'Ce code n’est pas correct. Il reste 1 essai.',
    'Email verification is turned off on this server.': 'La vérification par e-mail est désactivée sur ce serveur.',
    'Email sending is not set up on this server yet.': 'L’envoi d’e-mails n’est pas encore configuré sur ce serveur.',
    "Make a set of 10 cards": "Créer une série de 10 cartes",
    "No sets are ready to quiz yet. Keep creating flash cards—your set will be ready after 10 cards.": "Aucune série n’est encore prête. Continuez à créer des cartes : la série sera prête après 10 cartes.",
    "You finished all 10 cards in": "Vous avez terminé les 10 cartes de",
    "Account": "Compte",
    "Your account": "Votre compte",
    "Change your password or delete your account.": "Changez votre mot de passe ou supprimez votre compte.",
    "Change password": "Changer le mot de passe",
    "Current password": "Mot de passe actuel",
    "New password": "Nouveau mot de passe",
    "Type the new password again": "Saisissez à nouveau le nouveau mot de passe",
    "The new passwords do not match.": "Les nouveaux mots de passe ne correspondent pas.",
    "Your password was changed. Other devices were signed out.": "Votre mot de passe a été changé. Les autres appareils ont été déconnectés.",
    "Delete account": "Supprimer le compte",
    "This deletes your account, flash cards, drawings, coins and pets for good. It cannot be undone.": "Cela supprime définitivement votre compte, vos cartes, vos dessins, vos pièces et vos animaux. C’est irréversible.",
    "Type your username to confirm": "Saisissez votre nom d’utilisateur pour confirmer",
    "Deleting...": "Suppression...",
    "Delete my account": "Supprimer mon compte",
    "Your current password is not correct.": "Votre mot de passe actuel n’est pas correct.",
    "Too many wrong passwords. Please try again in 15 minutes.": "Trop de mots de passe incorrects. Réessayez dans 15 minutes.",
    "Choose a new password that is different from the current one.": "Choisissez un nouveau mot de passe différent de l’actuel.",
    "coin for reviewing!": "pièce pour la révision !",
    "Show the meaning in my language": "Voir le sens dans ma langue",
    "The translation is not available right now.": "La traduction n’est pas disponible pour le moment.",
  },
}

const LanguageContext = createContext(null)

export function LanguageProvider({ children }) {
  const [language, setLanguageState] = useState(() => {
    try {
      const saved = window.localStorage.getItem(LANGUAGE_KEY)
      return ['en', 'es', 'fr'].includes(saved) ? saved : 'en'
    } catch {
      return 'en'
    }
  })

  const setLanguage = (nextLanguage) => {
    if (!['en', 'es', 'fr'].includes(nextLanguage)) return
    setLanguageState(nextLanguage)
    try {
      window.localStorage.setItem(LANGUAGE_KEY, nextLanguage)
    } catch {
      // Language selection still works for the current page if storage is unavailable.
    }
  }

  useEffect(() => {
    document.documentElement.lang = language
  }, [language])

  const value = useMemo(() => ({
    language,
    setLanguage,
    t: (text) => translations[language]?.[text] ?? text,
  }), [language])

  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>
}

export function useLanguage() {
  const context = useContext(LanguageContext)
  if (!context) throw new Error('useLanguage must be used within LanguageProvider')
  return context
}

const definitionCache = new Map()

export function translateDefinition(text, language) {
  return translateText(text, 'en', language)
}

// A picture search typed in Spanish or French, in English: picture tags, hand-picked
// pictures and the safety filter all work in English. Falls back to the typed text.
export async function translateSearchToEnglish(text, language) {
  const translated = await translateText(text, language, 'en')
  return translated.replace(/[.!?¡¿"“”]/g, '').trim().toLowerCase() || text
}

async function translateText(text, from, to) {
  if (!text || from === to) return text
  const key = `${from}>${to}:${text}`
  if (definitionCache.has(key)) return definitionCache.get(key)

  try {
    const params = new URLSearchParams({ q: text, langpair: `${from}|${to}` })
    const response = await fetch(`https://api.mymemory.translated.net/get?${params}`)
    if (!response.ok) return text
    const data = await response.json()
    const translated = data?.responseData?.translatedText
    const result = typeof translated === 'string' && data?.responseStatus === 200 ? translated : text
    definitionCache.set(key, result)
    return result
  } catch {
    return text
  }
}
