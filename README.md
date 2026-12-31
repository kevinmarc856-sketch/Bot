# Channel Manager — Telegram + WhatsApp Cloud API

Panneau Telegram privé pour enregistrer des contacts qui ont accepté de recevoir une invitation WhatsApp, puis leur envoyer un modèle de message contenant le lien d'une chaîne.

## Limites importantes
- Ce projet envoie une invitation. Il ne suit pas une chaîne à la place du destinataire.
- Le destinataire choisit lui-même de suivre la chaîne dans WhatsApp.
- Ajoute uniquement des contacts qui ont accepté de recevoir le message.
- L'envoi initial par WhatsApp Cloud API nécessite un modèle de message approuvé par Meta.
- Ce projet n'utilise pas Baileys et ne prend pas en charge des sessions WhatsApp multiples.

## Déploiement Render
1. Crée un dépôt GitHub et téléverse les fichiers.
2. Dans Render, crée un **Background Worker** depuis ce dépôt.
3. Ajoute les variables d'environnement décrites dans `.env.example`.
4. Configure dans WhatsApp Manager un modèle approuvé nommé `channel_invitation`, en français, avec un paramètre texte dans le corps pour le lien.
5. Renseigne les variables Meta et déploie.

## Utilisation Telegram
- `/start` : ouvrir le panneau.
- `/add +509XXXXXXXX Nom oui` : enregistrer un contact qui a explicitement accepté de recevoir l'invitation.
- Utilise ensuite **Envoyer une invitation** dans le menu pour choisir un contact.

## Données
La base SQLite est locale et peut être perdue lors d'un redéploiement ou remplacement d'instance Render. Pour une conservation durable, configure PostgreSQL et adapte la couche de base de données avant un usage prolongé.
